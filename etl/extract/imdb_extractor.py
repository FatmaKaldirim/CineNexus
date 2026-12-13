"""Chunked, read-only processing of IMDb Basics and Ratings archives."""

import hashlib
import re
import sqlite3
import tempfile
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass, field, fields
from datetime import UTC, datetime
from math import isfinite
from pathlib import Path
from time import monotonic
from typing import TypedDict, Unpack
from uuid import uuid4

import numpy as np
import pandas as pd

from etl.config import Config
from etl.extract._imdb_dataset import (
    BASICS_COLUMNS,
    GENRES,
    ID_PATTERN,
    RATINGS_COLUMNS,
    Dataset,
    typed_basics,
    typed_ratings,
)
from etl.extract._imdb_index import IMDbIndex
from etl.utils.exceptions import (
    ConfigurationError,
    DataValidationError,
    ExtractionError,
)
from etl.utils.file_utils import RawJSONStore
from etl.utils.logger import get_logger
from etl.utils.security import safe_label

_VERSION = "1"
_JOINED_COLUMNS = BASICS_COLUMNS + RATINGS_COLUMNS[1:]
_JOINED_DTYPES = {
    "isAdult": "boolean",
    "startYear": "Int32",
    "endYear": "Int32",
    "runtimeMinutes": "Int64",
    "averageRating": "Float64",
    "numVotes": "Int64",
}
_LOG_CONTEXT = {"source": "IMDb", "operation": "extract"}


def _utc() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _positive(value: object, name: str, maximum: int) -> int:
    if type(value) is not int or not 1 <= value <= maximum:
        raise DataValidationError(f"{name} must be between 1 and {maximum}.")
    return value


def _identifier(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(ID_PATTERN, value):
        raise DataValidationError("Invalid IMDb title identifier.")
    return value


def _local_path(value: str | Path) -> Path:
    if str(value).startswith(("\\\\", "//")) or "://" in str(value):
        raise ConfigurationError("IMDb archive paths must be local files.")
    return Path(value)


def _records(frame: pd.DataFrame) -> list[dict[str, object]]:
    # Only bounded lookups or samples use this conversion.
    return frame.astype(object).where(frame.notna(), None).to_dict("records")


def _json_scalar(value: object) -> object:
    if value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and np.isnan(value):
        return None
    return value


@dataclass
class IMDbRun:
    """Measured progress and quality counters for one operation."""

    operation: str
    filters: dict[str, object]
    source: str = "imdb"
    run_id: str = field(default_factory=lambda: uuid4().hex)
    started_at: str = field(default_factory=_utc)
    finished_at: str | None = None
    status: str = "running"
    basics_rows_read: int = 0
    ratings_rows_read: int = 0
    basics_chunks: int = 0
    ratings_chunks: int = 0
    basics_complete: bool = False
    ratings_complete: bool = False
    basics_quality_rows: int = 0
    ratings_quality_rows: int = 0
    movie_rows: int = 0
    matched_rating_rows: int = 0
    unmatched_rating_rows: int = 0
    ratings_without_basics: int | None = None
    invalid_rows: int = 0
    duplicate_rows: int = 0
    output_rows: int = 0
    peak_chunk_dataframe_bytes: int = 0
    temporary_index_bytes: int = 0
    duration_seconds: float = 0
    quality: Counter[str] = field(default_factory=Counter)
    filtered: Counter[str] = field(default_factory=Counter)
    title_types_seen: Counter[str] = field(default_factory=Counter)
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        """Return JSON-ready metrics, including the scanned scope."""
        info = {item.name: getattr(self, item.name) for item in fields(self)}
        for name in ("quality", "filtered", "title_types_seen"):
            info[name] = dict(info[name])
        info["filtered_rows"] = sum(self.filtered.values())
        info["chunks_processed"] = self.basics_chunks + self.ratings_chunks
        return info


class _Filters(TypedDict, total=False):
    title_types: Iterable[str] | None
    genres: Iterable[str] | None
    genre_mode: str
    include_adult: bool | None
    start_year: int | None
    end_year: int | None
    min_rating: float | None
    max_rating: float | None
    min_votes: int | None
    max_votes: int | None


@dataclass(frozen=True)
class _Selection:
    title_types: tuple[str, ...]
    include_adult: bool
    genres: tuple[str, ...]
    genre_mode: str
    start_year: int | None
    end_year: int | None
    min_rating: float | None
    max_rating: float | None
    min_votes: int | None
    max_votes: int | None

    def describe(self) -> dict[str, object]:
        return {item.name: getattr(self, item.name) for item in fields(self)}


def _tokens(
    values: Iterable[str], name: str, *, known: frozenset[str] | None = None
) -> tuple[str, ...]:
    if not isinstance(values, Iterable) or isinstance(values, (str, bytes)):
        raise DataValidationError(f"{name} must be a collection of values.")
    result = []
    for value in values:
        if not isinstance(value, str) or (
            value not in known if known is not None
            else not value.isascii() or not value.isalpha()
        ):
            raise DataValidationError(f"Invalid {name} value.")
        if value not in result:
            result.append(value)
    if not result:
        raise DataValidationError(f"{name} cannot be empty.")
    return tuple(result)


def _selection(
    *,
    title_types: Iterable[str] | None = None,
    genres: Iterable[str] | None = None,
    genre_mode: str = "ANY",
    include_adult: bool | None = None,
    start_year: int | None = None,
    end_year: int | None = None,
    min_rating: float | None = None,
    max_rating: float | None = None,
    min_votes: int | None = None,
    max_votes: int | None = None,
) -> _Selection:
    types = _tokens(
        Config.IMDB_TITLE_TYPES if title_types is None else title_types,
        "title_types",
    )
    selected_genres = (
        () if genres is None else _tokens(genres, "genres", known=GENRES)
    )
    if not isinstance(
        genre_mode,
        str
    ) or genre_mode.upper() not in {"ANY", "ALL"}:
        raise DataValidationError("genre_mode must be ANY or ALL.")
    adult = (
        Config.IMDB_INCLUDE_ADULT if include_adult is None else include_adult
    )
    if type(adult) is not bool:
        raise DataValidationError("include_adult must be a boolean.")
    for name, low, high, lower, upper, integer in (
        ("year", start_year, end_year, 1, 9999, True),
        ("rating", min_rating, max_rating, 1, 10, False),
        ("votes", min_votes, max_votes, 0, 2**63 - 1, True),
    ):
        allowed = {int} if integer else {int, float}
        for value in (low, high):
            if value is not None and (
                type(value) not in allowed or not lower <= value <= upper
                or (type(value) is float and not isfinite(value))
            ):
                raise DataValidationError(f"Invalid IMDb {name} filter.")
        if low is not None and high is not None and low > high:
            raise DataValidationError(f"Reversed IMDb {name} filter range.")
    return _Selection(
        types, adult, selected_genres, genre_mode.upper(),
        start_year, end_year,
        min_rating, max_rating, min_votes, max_votes,
    )


def _genre_match(text: str, targets: set[str], mode: str) -> bool:
    actual = set(text.split(","))
    return targets <= actual if mode == "ALL" else bool(actual & targets)


class IMDbExtractor:
    """Process local IMDb archives through bounded Pandas frames.

    Identity matching uses a bounded-cache SQLite scratch index. Its lifetime
    is limited to the operation or the returned iterator. Measured results are
    available on last_run.
    """

    def __init__(
        self,
        basics_file: str | Path | None = None,
        ratings_file: str | Path | None = None,
        chunk_size: int | None = None,
    ) -> None:
        Config.validate_imdb()
        size = Config.IMDB_CHUNK_SIZE if chunk_size is None else chunk_size
        self.chunk_size = _positive(
            size, "chunk_size", Config.IMDB_MAX_CHUNK_SIZE
        )
        self.basics_file = _local_path(
            Config.IMDB_BASICS_FILE if basics_file is None else basics_file
        )
        self.ratings_file = _local_path(
            Config.IMDB_RATINGS_FILE if ratings_file is None else ratings_file
        )
        self._basics = Dataset("basics", self.basics_file, BASICS_COLUMNS)
        self._ratings = Dataset("ratings", self.ratings_file, RATINGS_COLUMNS)
        self._hashes: dict[tuple[Path, int, int], str] = {}
        self.last_run: IMDbRun | None = None
        self._logger = get_logger(__name__)

    def validate_files(self) -> dict[str, tuple[str, ...]]:
        """Check both schemas and GZIP headers without claiming a full scan."""
        try:
            headers = {item.label: item.header()
                       for item in (self._basics, self._ratings)}
        except (ExtractionError, DataValidationError) as error:
            self._logger.error("File validation failed error=%s",
                               type(error).__name__, extra=_LOG_CONTEXT)
            raise
        self._logger.info("Archive headers validated", extra=_LOG_CONTEXT)
        return headers

    def _sha256(self, path: Path, size: int, modified: int) -> str:
        key = (path, size, modified)
        if key not in self._hashes:
            with path.open("rb") as stream:
                self._hashes[key] = hashlib.file_digest(
                    stream,
                    "sha256"
                ).hexdigest()
        return self._hashes[key]

    def get_dataset_info(self, *, include_sha256: bool = False) -> dict:
        """Return archive metadata and schemas without loading data rows."""
        headers = self.validate_files()
        datasets = {}
        try:
            for item in (self._basics, self._ratings):
                info = item.path.stat()
                dataset = {
                    "filename": item.path.name,
                    "size_bytes": info.st_size,
                    "modified_at": datetime.fromtimestamp(
                        info.st_mtime, UTC
                    ).isoformat(timespec="seconds"),
                    "columns": list(headers[item.label]),
                    "unexpected_columns": [
                        name for name in headers[item.label]
                        if name not in item.columns
                    ],
                }
                if include_sha256:
                    dataset["sha256"] = self._sha256(
                        item.path, info.st_size, info.st_mtime_ns
                    )
                datasets[item.label] = dataset
        except OSError:
            raise ExtractionError(
                "IMDb file metadata could not be read."
            ) from None
        return {
            "source": "imdb",
            "dataset_url": safe_label(Config.IMDB_DATASET_URL),
            "datasets": datasets,
            "data_directory": str(Config.IMDB_DATA_DIR),
            "raw_directory": str(Config.RAW_DATA_DIR),
            "processed_directory": str(Config.PROCESSED_DATA_DIR / "imdb"),
            "processing_version": _VERSION,
        }

    def record_metadata(
        self, row: Mapping[str, object], *, filters: Mapping | None = None,
    ) -> dict[str, object]:
        """Wrap a JSON-ready source row with separate provenance fields."""
        key = _identifier(row.get("tconst"))
        return {
            "source": "imdb",
            "entity_type": row.get("titleType"),
            "source_id": key,
            "processed_at": _utc(),
            "dataset_files": [self.basics_file.name, self.ratings_file.name],
            "processing_version": _VERSION,
            "filters": dict(filters or {}),
            "data": {key: _json_scalar(value) for key, value in row.items()},
        }

    @contextmanager
    def _operation(
        self, name: str, sources: tuple[str, ...],
        filters: dict[str, object] | None = None,
    ) -> Iterator[IMDbRun]:
        run = IMDbRun(name, filters or {})
        self.last_run = run
        start = monotonic()
        self._logger.info("Starting %s run=%s", name, run.run_id,
                          extra=_LOG_CONTEXT)
        try:
            yield run
        except GeneratorExit:
            run.status = "partial"
            raise
        except (
            OSError,
            sqlite3.Error,
            MemoryError,
            pd.errors.MergeError
        ) as error:
            run.status = "failed"
            run.errors.append(type(error).__name__)
            raise ExtractionError(
                f"IMDb {name} failed ({type(error).__name__})."
            ) from None
        except Exception as error:
            run.status = "failed"
            run.errors.append(type(error).__name__)
            raise
        finally:
            if run.status == "running":
                complete = all(
                    getattr(run, f"{kind}_complete") for kind in sources
                )
                run.status = "completed" if complete else "partial"
            run.duration_seconds = monotonic() - start
            run.finished_at = _utc()
            if run.errors or run.duplicate_rows or run.invalid_rows:
                self._logger.warning(
                    "IMDb quality summary invalid=%d duplicates=%d errors=%s",
                    run.invalid_rows, run.duplicate_rows, ",".join(run.errors),
                    extra=_LOG_CONTEXT,
                )
            self._logger.info(
                "Finished %s status=%s basics=%d ratings=%d matched=%d "
                "filtered=%d output=%d seconds=%.3f",
                name, run.status, run.basics_rows_read, run.ratings_rows_read,
                run.matched_rating_rows, sum(run.filtered.values()),
                run.output_rows, run.duration_seconds, extra=_LOG_CONTEXT,
            )

    @staticmethod
    @contextmanager
    def _index(run: IMDbRun) -> Iterator[IMDbIndex]:
        with tempfile.TemporaryDirectory(
            prefix="cinenexus-imdb-index-"
        ) as path:
            with closing(
                sqlite3.connect(Path(path) / "index.sqlite")
            ) as database:
                index = IMDbIndex(database)
                try:
                    yield index
                finally:
                    run.temporary_index_bytes = index.allocated_bytes()

    def _read(
        self, item: Dataset, run: IMDbRun, *, max_rows: int | None = None
    ) -> Iterator[pd.DataFrame]:
        kind = item.label
        size = self.chunk_size if max_rows is None else min(
            max_rows,
            self.chunk_size
        )
        self._logger.info("Reading IMDb %s chunks", kind, extra=_LOG_CONTEXT)
        for frame in item.chunks(size, item.columns, max_rows=max_rows):
            if frame.empty:
                continue
            if kind == "basics":
                run.basics_rows_read += len(frame)
                run.basics_chunks += 1
                count = run.basics_chunks
                rows = run.basics_rows_read
                run.title_types_seen.update({
                    key: int(value)
                    for key, value in frame["titleType"].value_counts().items()
                })
            else:
                run.ratings_rows_read += len(frame)
                run.ratings_chunks += 1
                count = run.ratings_chunks
                rows = run.ratings_rows_read
            chunk_bytes = int(frame.memory_usage(deep=True).sum())
            run.peak_chunk_dataframe_bytes = max(
                run.peak_chunk_dataframe_bytes, chunk_bytes
            )
            if count == 1 or count % 10 == 0:
                self._logger.debug(
                    "IMDb %s chunk=%d rows_processed=%d",
                    kind, count, rows, extra=_LOG_CONTEXT,
                )
            yield frame
        if max_rows is None:
            if kind == "basics":
                run.basics_complete = True
            else:
                run.ratings_complete = True

    @staticmethod
    def _valid_ids(
        frame: pd.DataFrame, kind: str, run: IMDbRun
    ) -> pd.DataFrame:
        keys = frame["tconst"]
        valid = keys.str.fullmatch(ID_PATTERN, na=False)
        invalid_count = len(keys) - int(valid.sum())
        missing_count = int(keys.isna().sum())
        run.invalid_rows += invalid_count
        run.quality[f"{kind}.tconst_missing"] += missing_count
        run.quality[f"{kind}.tconst_invalid"] += invalid_count - missing_count
        return frame if not invalid_count else frame.loc[valid]

    @staticmethod
    def _dedup(
        frame: pd.DataFrame, kind: str, run: IMDbRun, index: IMDbIndex,
        ratings: pd.DataFrame | None = None,
    ) -> pd.Series:
        keep, identical, conflicts = index.add(kind, frame, ratings)
        run.duplicate_rows += identical + conflicts
        run.quality[f"{kind}.duplicate_identical"] += identical
        run.quality[f"{kind}.duplicate_conflicting"] += conflicts
        if conflicts:
            raise DataValidationError(
                f"IMDb {kind}: conflicting duplicate tconst records."
            )
        return keep

    @staticmethod
    def _types_and_years(
        data: pd.DataFrame, settings: _Selection, run: IMDbRun
    ) -> pd.DataFrame:
        if not settings.include_adult:
            adult = data["isAdult"]
            run.filtered["adult"] += int(adult.sum())
            run.filtered["adult_unknown"] += int(adult.isna().sum())
            data = data.loc[adult.eq(False).fillna(False)]
        run.movie_rows += int(data["titleType"].eq("movie").sum())
        if settings.start_year is not None or settings.end_year is not None:
            year = data["startYear"]
            keep = year.between(
                1 if settings.start_year is None else settings.start_year,
                9999 if settings.end_year is None else settings.end_year,
            ).fillna(False)
            run.filtered["year"] += len(data) - int(keep.sum())
            data = data.loc[keep]
        if settings.genres:
            genres = data["genres"]
            targets = set(settings.genres)
            valid = {
                text for text in genres.dropna().unique()
                if _genre_match(text, targets, settings.genre_mode)
            }
            keep = genres.isin(valid)
            run.filtered["genres"] += len(data) - int(keep.sum())
            data = data.loc[keep]
        return data

    def _basics_chunks(
        self,
        run: IMDbRun,
        index: IMDbIndex,
        *,
        selection: _Selection | None = None,
        ids: set[str] | None = None,
    ) -> Iterator[pd.DataFrame]:
        for raw in self._read(self._basics, run):
            valid = self._valid_ids(raw, "basics", run)
            if ids is not None:
                valid = valid.loc[valid["tconst"].isin(ids)]
            keep = self._dedup(valid, "basics", run, index)
            if not keep.all():
                valid = valid.loc[keep]
            if selection is not None:
                match = valid["titleType"].isin(selection.title_types)
                run.filtered["title_type"] += len(valid) - int(match.sum())
                valid = valid.loc[match]
            if valid.empty:
                continue
            run.basics_quality_rows += len(valid)
            data, invalid = typed_basics(valid, run.quality)
            run.invalid_rows += invalid
            if selection is not None:
                data = self._types_and_years(data, selection, run)
            if not data.empty:
                yield data

    def _ratings_chunks(
        self, run: IMDbRun, index: IMDbIndex, ids: set[str] | None = None,
    ) -> Iterator[pd.DataFrame]:
        for raw in self._read(self._ratings, run):
            valid = self._valid_ids(raw, "ratings", run)
            if ids is not None:
                valid = valid.loc[valid["tconst"].isin(ids)]
            if valid.empty:
                continue
            run.ratings_quality_rows += len(valid)
            ratings, invalid = typed_ratings(valid, run.quality)
            run.invalid_rows += invalid
            keep = self._dedup(valid, "ratings", run, index, ratings)
            if keep.all():
                yield ratings
            elif keep.any():
                yield ratings.loc[keep]

    @staticmethod
    def _apply_rating_filters(
        data: pd.DataFrame, selection: _Selection, run: IMDbRun
    ) -> pd.DataFrame:
        for column, label, low, high in (
            (
                "averageRating",
                "rating",
                selection.min_rating,
                selection.max_rating
            ),
            ("numVotes", "votes", selection.min_votes, selection.max_votes),
        ):
            if low is None and high is None:
                continue
            values = data[column]
            keep = values.notna()
            if low is not None:
                keep &= values.ge(low).fillna(False)
            if high is not None:
                keep &= values.le(high).fillna(False)
            run.filtered[label] += len(data) - int(keep.sum())
            data = data.loc[keep]
        return data

    def _merged(
        self, run: IMDbRun, index: IMDbIndex, selection: _Selection,
        ids: set[str] | None = None,
    ) -> Iterator[pd.DataFrame]:
        # Consume ratings into the bounded-cache scratch index once.
        for _ in self._ratings_chunks(run, index, ids):
            pass
        for basics in self._basics_chunks(
            run, index, selection=selection, ids=ids
        ):
            ratings = index.ratings_for(basics["tconst"].tolist())
            joined = basics.merge(
                ratings, on="tconst", how="left", validate="one_to_one",
                indicator=True, sort=False,
            )
            matched = int(joined["_merge"].eq("both").sum())
            run.matched_rating_rows += matched
            run.unmatched_rating_rows += len(joined) - matched
            data = self._apply_rating_filters(
                joined.drop(columns="_merge"), selection, run
            )
            if not data.empty:
                yield data
        if run.basics_complete and run.ratings_complete:
            run.ratings_without_basics = index.ratings_without_basics()

    def _raw_stream(
        self, kind: str, selection: _Selection | None = None
    ) -> Iterator[pd.DataFrame]:
        name = "iter_titles" if selection is not None else f"iter_{kind}"
        filters = selection.describe() if selection is not None else None
        with self._operation(
            name,
            (kind,),
            filters
        ) as run, self._index(run) as index:
            chunks = (
                self._basics_chunks(run, index, selection=selection)
                if kind == "basics"
                else self._ratings_chunks(run, index)
            )
            with closing(chunks):
                for data in chunks:
                    run.output_rows += len(data)
                    yield data

    def iter_basics(self) -> Iterator[pd.DataFrame]:
        """Yield all valid-identity Basics chunks with source column names."""
        return self._raw_stream("basics")

    def iter_ratings(self) -> Iterator[pd.DataFrame]:
        """Yield ratings chunks after validation and duplicate checks."""
        return self._raw_stream("ratings")

    def iter_titles(
        self, *, title_types: Iterable[str] | None = None,
        include_adult: bool | None = None,
    ) -> Iterator[pd.DataFrame]:
        """Filter title types and adult status using Basics alone."""
        selection = _selection(
            title_types=title_types, include_adult=include_adult
        )
        return self._raw_stream("basics", selection)

    def iter_movies(
        self, *, limit: int | None = None, **filters: Unpack[_Filters]
    ) -> Iterator[pd.DataFrame]:
        """Yield joined title frames and keep unrated titles by default."""
        settings = _selection(**filters)
        if limit is not None:
            _positive(limit, "limit", Config.IMDB_MAX_RESULT_LIMIT)
        return self._movie_stream(settings, limit)

    def _movie_stream(
        self, selection: _Selection, limit: int | None
    ) -> Iterator[pd.DataFrame]:
        filters = selection.describe() | {"limit": limit}
        with self._operation(
            "iter_movies", ("basics", "ratings"), filters
        ) as run, self._index(run) as index:
            with closing(self._merged(run, index, selection)) as chunks:
                for data in chunks:
                    if limit is not None:
                        data = data.iloc[:limit - run.output_rows]
                    run.output_rows += len(data)
                    yield data
                    if limit is not None and run.output_rows >= limit:
                        return

    def get_movies_by_imdb_ids(
        self, imdb_ids: Iterable[str], **filters: Unpack[_Filters]
    ) -> dict[str, object]:
        """Report found records in request order and list missing IDs."""
        if not isinstance(imdb_ids, Iterable) or isinstance(
            imdb_ids,
            (str, bytes)
        ):
            raise DataValidationError("Supply a collection of IMDb title IDs.")
        settings = _selection(**filters)
        requested: dict[str, None] = {}
        submitted = 0
        for value in imdb_ids:
            submitted += 1
            if submitted > Config.IMDB_MAX_LOOKUP_IDS:
                raise DataValidationError("IMDb lookup ID limit exceeded.")
            requested[_identifier(value)] = None

        found: dict[str, dict[str, object]] = {}
        sources = ("basics", "ratings") if requested else ()
        with self._operation(
            "lookup", sources, settings.describe() | {
                "requested_ids": submitted
            }
        ) as run:
            if requested:
                with self._index(run) as index:
                    for frame in self._merged(
                        run,
                        index,
                        settings,
                        set(requested)
                    ):
                        for record in _records(frame):
                            found[record["tconst"]] = record
            records = [found[value] for value in requested if value in found]
            run.output_rows = len(records)
        return {
            "records": records,
            "found_ids": [record["tconst"] for record in records],
            "missing_ids": [
                value for value in requested if value not in found
            ],
            "duplicate_query_ids": submitted - len(requested),
            "summary": run.as_dict(),
        }

    def get_movie_by_imdb_id(
        self, imdb_id: str, **filters: Unpack[_Filters]
    ) -> dict[str, object] | None:
        """Look up one title and return None when it is absent or filtered."""
        outcome = self.get_movies_by_imdb_ids([imdb_id], **filters)
        return next(iter(outcome["records"]), None)

    def get_top_rated_movies(
        self, *, limit: int | None = None, min_votes: int | None = None,
        **filters: Unpack[_Filters],
    ) -> pd.DataFrame:
        """Find a bounded top-N by rating, votes and then ascending IMDb ID."""
        size = Config.IMDB_TOP_RATED_LIMIT if limit is None else limit
        _positive(size, "limit", Config.IMDB_MAX_RESULT_LIMIT)
        votes = Config.IMDB_MIN_VOTES if min_votes is None else min_votes
        settings = _selection(min_votes=votes, **filters)
        info = settings.describe() | {"limit": size}
        top: pd.DataFrame | None = None
        columns = ["averageRating", "numVotes", "tconst"]
        order = [False, False, True]
        with self._operation(
            "top_rated", ("basics", "ratings"), info
        ) as run, self._index(run) as index:
            for frame in self._merged(run, index, settings):
                rated = frame.loc[frame["averageRating"].notna()]
                run.filtered["unrated_top"] += len(frame) - len(rated)
                if rated.empty:
                    continue
                winners = rated.sort_values(
                    columns,
                    ascending=order
                ).head(size)
                top = (
                    winners if top is None else
                    pd.concat((top, winners), ignore_index=True)
                    .sort_values(columns, ascending=order).head(size)
                )
            if top is None:
                top = pd.DataFrame({
                    name: pd.Series(dtype=_JOINED_DTYPES.get(name, "string"))
                    for name in _JOINED_COLUMNS
                })
            top = top.reset_index(drop=True)
            run.output_rows = len(top)
        return top

    def inspect_dataset(self, *, sample_size: int | None = None) -> dict:
        """Inspect a bounded leading sample from each archive."""
        limit = (
            Config.IMDB_VALIDATION_SAMPLE_SIZE
            if sample_size is None else sample_size
        )
        _positive(limit, "sample_size", Config.IMDB_MAX_RESULT_LIMIT)
        info = self.get_dataset_info()
        samples = {}
        with self._operation(
            "sample", ("basics", "ratings"), {"sample_size_per_file": limit}
        ) as run:
            for item, transform in (
                (self._basics, typed_basics), (self._ratings, typed_ratings)
            ):
                example_rows = []
                dtypes = {}
                for raw in self._read(item, run, max_rows=limit):
                    valid = self._valid_ids(raw, item.label, run)
                    frame, invalid = transform(valid, run.quality)
                    run.invalid_rows += invalid
                    if item.label == "basics":
                        run.basics_quality_rows += len(frame)
                    else:
                        run.ratings_quality_rows += len(frame)
                    run.output_rows += len(frame)
                    dtypes = {
                        key: str(value) for key,
                        value in frame.dtypes.items()
                    }
                    example_rows.extend(_records(frame))
                samples[item.label] = {
                    "dtypes": dtypes,
                    "records": example_rows
                }
        return {"metadata": info, "samples": samples, "summary": run.as_dict()}

    def write_sample(
        self, store: RawJSONStore, relative_path: str | Path,
        rows: Iterable[Mapping[str, object]],
    ) -> Path:
        """Explicitly write a bounded sample to a caller-approved store."""
        limit = _positive(Config.ETL_BATCH_SIZE, "ETL_BATCH_SIZE",
                          Config.IMDB_MAX_RESULT_LIMIT)
        sample = []
        for row in rows:
            if len(sample) == limit:
                raise DataValidationError(
                    "IMDb sample exceeds ETL_BATCH_SIZE."
                )
            sample.append(self.record_metadata(row))
        try:
            return store.write_json(relative_path, sample)
        except DataValidationError:
            raise
        except (OSError, ValueError, TypeError) as error:
            raise ExtractionError(
                f"IMDb sample write failed ({type(error).__name__})."
            ) from None
