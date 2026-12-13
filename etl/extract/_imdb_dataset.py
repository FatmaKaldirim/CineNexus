"""Strict local IMDb TSV ingestion and source-level value checks."""

import csv
import gzip
import io
from collections import Counter
from collections.abc import Buffer, Iterator
from dataclasses import dataclass
from pathlib import Path
from zlib import error as ZlibError

import pandas as pd

from etl.utils.exceptions import DataValidationError, ExtractionError

ID_PATTERN = r"tt[0-9]+"
BASICS_COLUMNS = (
    "tconst", "titleType", "primaryTitle", "originalTitle", "isAdult",
    "startYear", "endYear", "runtimeMinutes", "genres",
)
RATINGS_COLUMNS = ("tconst", "averageRating", "numVotes")
GENRES = frozenset({
    "Action", "Adult", "Adventure", "Animation", "Biography", "Comedy",
    "Crime", "Documentary", "Drama", "Family", "Fantasy", "Film-Noir",
    "Game-Show", "History", "Horror", "Music", "Musical", "Mystery",
    "News", "Reality-TV", "Romance", "Sci-Fi", "Short", "Sport",
    "Talk-Show", "Thriller", "War", "Western",
})
_MAX_INT64 = "9223372036854775807"
_SOURCE_ERRORS = (
    OSError, EOFError, UnicodeError, ZlibError, pd.errors.ParserError,
    pd.errors.EmptyDataError,
)


@dataclass(frozen=True)
class Dataset:
    """Local archive and its known source columns."""

    label: str
    path: Path
    columns: tuple[str, ...]

    def header(self) -> tuple[str, ...]:
        """Verify GZIP opening, UTF-8 headers and presence of unparsed data."""
        try:
            if not self.path.is_file() or self.path.stat().st_size == 0:
                raise ExtractionError(
                    f"IMDb {self.label}: missing or empty source file."
                )
            with gzip.open(self.path, "rb") as stream:
                contents = stream.readline(65_537)
                if not contents or len(contents) > 65_536:
                    raise DataValidationError(
                        f"IMDb {self.label}: missing or oversized TSV header."
                    )
                names = tuple(
                    contents.decode("utf-8-sig").rstrip("\r\n").split("\t")
                )
                if any(not column or not column.isidentifier()
                       for column in names):
                    raise DataValidationError(
                        f"IMDb {self.label}: invalid TSV column name."
                    )
                if len(names) != len(set(names)):
                    raise DataValidationError(
                        f"IMDb {self.label}: duplicate TSV columns."
                    )
                missing = sorted(set(self.columns) - set(names))
                if missing:
                    fields = ", ".join(missing)
                    raise DataValidationError(
                        f"IMDb {self.label}: missing columns {fields}."
                    )
                if not stream.read(1):
                    raise DataValidationError(
                        f"IMDb {self.label}: archive has no data rows."
                    )
                return names
        except _SOURCE_ERRORS as error:
            raise ExtractionError(
                f"IMDb {self.label}: unreadable GZIP header "
                f"({type(error).__name__})."
            ) from None

    def chunks(
        self, size: int, columns: tuple[str, ...], *,
        max_rows: int | None = None,
    ) -> Iterator[pd.DataFrame]:
        """Parse GZIP into chunks and check each physical row's width."""
        width = len(self.header())
        try:
            with gzip.open(self.path, "rb") as archive:
                with io.BufferedReader(
                    _CheckedTSV(archive, width, self.label)
                ) as source:
                    with pd.read_csv(
                        source, sep="\t", encoding="utf-8-sig",
                        compression=None, quoting=csv.QUOTE_NONE,
                        dtype={column: pd.StringDtype(storage="python")
                               for column in columns},
                        usecols=list(columns), chunksize=size, nrows=max_rows,
                        keep_default_na=False, na_values=["\\N"],
                        skip_blank_lines=False, on_bad_lines="error",
                    ) as reader:
                        for frame in reader:
                            if tuple(frame.columns) != columns:
                                frame = frame.loc[:, list(columns)]
                            yield frame
        except _SOURCE_ERRORS as error:
            raise ExtractionError(
                f"IMDb {self.label}: archive could not be fully read "
                f"({type(error).__name__})."
            ) from None


class _CheckedTSV(io.RawIOBase):
    """Check field counts before Pandas can pad or discard malformed fields."""

    def __init__(
        self, stream: gzip.GzipFile, width: int, label: str
    ) -> None:
        self._stream = stream
        self._tabs_expected = width - 1
        self._label = label
        self._line = 1
        self._tabs = 0
        self._pending = False

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Buffer) -> int:
        output = memoryview(buffer)
        if not output:
            return 0
        data = self._stream.read(len(output))
        if b"\x00" in data:
            raise DataValidationError(
                f"IMDb {self._label}: NUL byte in TSV input."
            )
        if data:
            segments = data.split(b"\n")
            for line in segments[:-1]:
                self._tabs += line.count(b"\t")
                self._check_width()
                self._line += 1
                self._tabs = 0
                self._pending = False
            tail = segments[-1]
            if tail:
                self._pending = True
                self._tabs += tail.count(b"\t")
            output[:len(data)] = data
        elif self._pending:
            self._check_width()
            self._pending = False
        return len(data)

    def _check_width(self) -> None:
        if self._tabs != self._tabs_expected:
            raise DataValidationError(
                f"IMDb {self._label}: invalid TSV field count at "
                f"line {self._line}."
            )


def _nullable_integer(
    source: pd.Series, name: str, quality: Counter[str],
    *, year: bool = False,
) -> tuple[pd.Series, pd.Series]:
    missing = source.isna()
    if year:
        valid = source.str.fullmatch(r"[0-9]{4}", na=False) & source.ne("0000")
        dtype = "Int32"
    else:
        digits = source.str.lstrip("0").replace("", "0")
        length = digits.str.len()
        in_range = (length < len(_MAX_INT64)) | (
            length.eq(len(_MAX_INT64)) & digits.le(_MAX_INT64)
        )
        valid = source.str.fullmatch(r"[0-9]+", na=False) & in_range
        dtype = "Int64"
    valid = valid.fillna(False)
    invalid = ~missing & ~valid
    quality[f"{name}_missing"] += int(missing.sum())
    quality[f"{name}_invalid"] += int(invalid.sum())
    return source.where(valid).astype(dtype), invalid


def _check_genres(values: pd.Series, quality: Counter[str]) -> None:
    quality["genres_missing"] += int(values.isna().sum())
    for text, count in values.value_counts().items():
        if not text.strip():
            quality["genres_empty"] += int(count)
            continue
        terms = text.split(",")
        unique = set(terms)
        if len(unique) < len(terms):
            quality["genres_repeated"] += int(count)
        if not unique <= GENRES or len(terms) > 3:
            quality["genres_unexpected"] += int(count)


def typed_basics(
    raw: pd.DataFrame, quality: Counter[str]
) -> tuple[pd.DataFrame, int]:
    """Convert IMDb numeric fields and count invalid rows once per chunk."""
    data = raw.copy(deep=False)
    adult = raw["isAdult"]
    invalid = adult.notna() & ~adult.isin(("0", "1"))
    quality["isAdult_invalid"] += int(invalid.sum())
    quality["isAdult_missing"] += int(adult.isna().sum())
    data["isAdult"] = adult.map({"0": False, "1": True}).astype("boolean")
    for name in ("startYear", "endYear", "runtimeMinutes"):
        data[name], bad = _nullable_integer(
            raw[name], name, quality, year=name != "runtimeMinutes"
        )
        invalid = invalid | bad
    quality["end_before_start"] += int(
        data["endYear"].lt(data["startYear"]).sum()
    )
    quality["runtimeMinutes_zero"] += int(data["runtimeMinutes"].eq(0).sum())
    _check_genres(raw["genres"], quality)
    return data, int(invalid.sum())


def typed_ratings(
    raw: pd.DataFrame, quality: Counter[str]
) -> tuple[pd.DataFrame, int]:
    """Keep the published rating and an exact nullable integer vote count."""
    data = raw.copy(deep=False)
    source = raw["averageRating"]
    rating = pd.to_numeric(source, errors="coerce").astype("Float64")
    valid = rating.between(1, 10).fillna(False)
    invalid = source.notna() & ~valid
    quality["averageRating_invalid"] += int(invalid.sum())
    quality["averageRating_missing"] += int(source.isna().sum())
    data["averageRating"] = rating.where(valid)
    data["numVotes"], bad = _nullable_integer(
        raw["numVotes"], "numVotes", quality
    )
    return data, int((invalid | bad).sum())
