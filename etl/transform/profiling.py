"""Read-only bounded Pandas inspection. Reports never serialize sample values."""

import io
import json
import math
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from etl.extract._imdb_dataset import BASICS_COLUMNS, RATINGS_COLUMNS, Dataset

IMDB = {"title.basics.tsv.gz": BASICS_COLUMNS, "title.ratings.tsv.gz": RATINGS_COLUMNS}
PRIVATE = re.compile(r"^key$|private|auth|pin$|phone|secret|password|passwd|token|authorization|api_?key|cookie|email|credential|session", re.I)
NUMERIC = set("startYear endYear runtimeMinutes numVotes averageRating budget revenue runtime "
              "popularity vote_count vote_average pageCount ratingsCount length duration_ms".split())


def bound(n: int) -> int:
    if type(n) is not int or not 1 <= n <= 10000:
        raise ValueError("Expected a sample size from 1 through 10000.")
    return n


def as_frame(data: dict | list) -> pd.DataFrame:
    """Flatten dictionaries for inspection only. Lists remain intact cells."""
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list) or not all(isinstance(row, dict) for row in data):
        raise ValueError("Expected JSON object or list of objects.")
    return pd.json_normalize(data)


def chunks(path: Path, limit: int = 1000, size: int = 500) -> Iterator[pd.DataFrame]:
    """Yield at most limit rows, retaining strings and leading zeros in TSV/CSV."""
    bound(limit)
    size = min(bound(size), limit)
    if path.name in IMDB:
        fields = IMDB[path.name]
        yield from Dataset(path.name, path, fields).chunks(size, fields, max_rows=limit)
        return
    if path.suffix == ".json":
        if path.stat().st_size > 8_000_000:
            raise ValueError("JSON exceeds inspection limit.")
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        yield as_frame(data[:limit] if isinstance(data, list) else data)
        return
    if not path.name.endswith((".tsv", ".tsv.gz", ".csv")):
        raise ValueError("Unsupported profiling format.")
    try:
        with pd.read_csv(path, sep="," if path.suffix == ".csv" else "\t",
                         chunksize=size, nrows=limit, dtype="string",
                         keep_default_na=False, na_values=[r"\N"]) as reader:
            yield from reader
    except pd.errors.EmptyDataError:
        yield pd.DataFrame()


def preview(frame: pd.DataFrame, n: int = 3) -> dict:
    """Local-only views. Do not pass these records to logs or reports."""
    n = min(bound(n), len(frame))
    return {"head": frame.head(n), "tail": frame.tail(n),
            "sample": frame.sample(n=n, random_state=42)}


def _scalar(value: object) -> object:
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    return value


EXPECTED = {
    "movie": "id imdb_id title original_title runtime budget revenue genres release_date",
    "person": "id name birthday deathday biography place_of_birth profile_path",
    "work": "key title authors first_publish_date covers",
    "edition": "key title publishers publish_date isbn_10 isbn_13 number_of_pages",
    "volume": "id volumeInfo.title volumeInfo.authors volumeInfo.publishedDate volumeInfo.pageCount",
    "release": "id title artist-credit date release-group media",
    "recording": "id title artist-credit length isrcs",
    "track_candidates": "id name album_id artists duration_ms isrc spotify_url",
    "providers": "movie_id provider_id provider_name country option logo_path",
    "bindings": "item.value prop.value value.value",
}
STRUCTURE = {
    "tmdb": "Film, kişi ve ülke bazlı sağlayıcı listeleri ayrı yapılardır.",
    "imdb": "Basics ve Ratings ayrı tablolar, tconst metin kimliğidir.",
    "open_library": "Work ve Edition farklı kimlik ve tarih alanları taşır.",
    "google_books": "Volume baskı bilgisini volumeInfo altında sunar.",
    "wikidata": "RDF bağlarında datatype her terimde bulunmayabilir.",
    "musicbrainz": "Release, medya, parça ve recording farklı düzeylerdir.",
    "spotify": "Spotify ID ve ISRC farklı kimliklerdir. Aday ilişkisi kesin eşleşme sayılmaz.",
}


def enrich(result: dict) -> dict:
    """Separate absent fields from present but null cells."""
    fields = result["fields"]
    expected = EXPECTED.get(result["category"], "").split()
    result["absent_fields"] = sorted(set(expected).difference(fields))
    result["structure"] = STRUCTURE.get(result["source"])
    result["missing_cells"] = sum(f["missing"] for f in fields.values())
    cells = result["rows"] * len(fields)
    result["missing_pct"] = round(100 * result["missing_cells"] / cells, 3) if cells else None
    return result


def profile(frame: pd.DataFrame, source: str, category: str, scope: str = "sample") -> dict:
    """Compute sample statistics without correcting or joining source records."""
    rows, width = frame.shape
    if not frame.columns.is_unique:
        raise ValueError("Ambiguous column names.")
    frame.info(buf=io.StringIO(), verbose=False)
    views = preview(frame)
    cols, issues = {}, []
    comparable = frame.map(_scalar)
    dtypes = frame.dtypes
    for i, key in enumerate(frame.columns):
        name = str(key)
        if PRIVATE.search(name) or not re.fullmatch(r"[\w.-]{1,100}", name):
            continue
        values = comparable[key]
        missing = int(values.isna().sum())
        counts = values.value_counts()
        detail = dict(dtype=str(dtypes.iloc[i]), missing=missing,
                      missing_pct=round(100 * missing / rows, 3) if rows else None,
                      blank=int(values.eq("").sum()), unique=int(values.nunique()),
                      nested=int(frame[key].map(lambda x: isinstance(x, (dict, list))).sum()))
        field = name.split(".")[-1]
        if not detail["nested"] and (field in NUMERIC or (pd.api.types.is_numeric_dtype(values)
                                and not pd.api.types.is_bool_dtype(values)
                                and not field.lower().endswith("id"))):
            # Convert only an independent statistical view, never the source column.
            nums = pd.to_numeric(values.mask(values.map(lambda x: isinstance(x, bool))),
                                 errors="coerce").astype(float)
            nums = nums[np.isfinite(nums)]
            detail.update(invalid=rows - missing - len(nums), zeros=int(nums.eq(0).sum()))
            if len(nums) and (scope != "live_sample" or len(nums) >= 3):
                detail["statistics"] = {k: float(v) for k, v in nums.describe().items()
                                        if math.isfinite(v)}
                lo, hi = nums.quantile([.25, .75])
                margin = 1.5 * (hi - lo)
                detail["possible_outliers"] = int((~nums.between(lo-margin, hi+margin)).sum())
            if detail["invalid"]:
                issues.append(name + ":invalid_numeric")
            if field in ("budget", "revenue", "pageCount") and detail["zeros"]:
                issues.append(name + ":ambiguous_zero")
        else:
            detail["largest_group_sizes"] = [int(n) for n in counts.head(5)]
            if field in ("titleType", "isAdult"):
                allowed = {"movie", "short", "tvMovie", "tvSeries", "tvEpisode", "tvMiniSeries",
                           "tvSpecial", "video", "videoGame", "tvShort", "tvPilot", "0", "1"}
                detail["distribution"] = {k: int(v) for k, v in counts.items() if k in allowed}
        if missing or detail["blank"]:
            issues.append(name + ":missing_or_blank")
        cols[name] = detail
    duplicate = int(comparable.duplicated().sum()) if width else 0
    return enrich(dict(source=source, category=category, scope=scope,
                inspected_at=datetime.now(UTC).isoformat(), rows=rows, columns=width,
                index_type=type(frame.index).__name__, memory_bytes=int(frame.memory_usage(deep=True).sum()),
                duplicate_rows=duplicate, fields=cols, issues=issues,
                preview_sizes={key: len(view) for key, view in views.items()},
                next_checks=["Eksik, sıfır ve sıra dışı değerlerin anlamını kaynaktan doğrula."] +
                (["Tekrarları silmeden önce kimlikleri incele."] if duplicate else [])))

