"""Source-local duplicate decisions over bounded, ordered samples."""

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from time import perf_counter
from typing import Iterable

import pandas as pd

from etl.extract._imdb_index import IMDbIndex
from etl.transform.cleaning import RULES
from etl.utils.exceptions import DataValidationError
from etl.utils.google_books_identifiers import canonical_isbn

KEYS = {
    "basics": "tconst", "ratings": "tconst", "work": "key", "edition": "key",
    "item": "source_id", "bindings": "item prop value",
    "cast": "movie_id id character", "crew": "movie_id id department job",
    "regions": "movie_id country", "providers": "movie_id country provider_id option",
}
TIMES = ("snapshot_date", "observed_at", "collected_at", "fetched_at", "as_of", "date")


@dataclass
class Decision:
    """Global zero-based positions, partitioned without writing source rows."""

    keep: list[int]
    review: list[int]
    removed: list[int]
    report: dict


def _freeze(value: object) -> tuple:
    """Compare dictionary contents independently of insertion order, preserving list order."""
    if isinstance(value, dict):
        return ("map", tuple(sorted((k, _freeze(v)) for k, v in value.items())))
    if isinstance(value, list):
        return ("list", tuple(map(_freeze, value)))
    return type(value).__name__, repr(value)


def _digest(value: object) -> bytes:
    return hashlib.sha256(repr(_freeze(value)).encode()).digest()


def _nested(value: object) -> int:
    """Count repeated list entries. Track positions and credit order must survive."""
    if isinstance(value, list):
        return len(value) - len(set(map(_freeze, value))) + sum(map(_nested, value))
    if isinstance(value, dict):
        return sum(map(_nested, value.values()))
    return 0


def _valid(value: object) -> bool:
    return (isinstance(value, (str, int)) and not isinstance(value, bool)
            and str(value).strip() not in ("", r"\N", "0"))


def _key(row: dict, kind: str) -> tuple | None:
    if kind in ("cast", "crew") and _valid(row.get("credit_id")):
        return ("credit", row["credit_id"])
    fields = KEYS.get(kind, "id").split()
    values = [row.get(k) for k in fields]
    if kind == "bindings":
        values = [v.get("value") if isinstance(v, dict) else v for v in values]
    if not all(map(_valid, values)):
        return None
    if kind in ("ratings", "basics") and not re.fullmatch(r"tt[0-9]+", str(values[0])):
        return None
    if kind in ("providers", "regions"):
        values.extend((k, str(row[k])) for k in TIMES if k in row and _valid(row[k]))
    if kind in ("tracks", "track", "track_candidates"):
        values.extend((k, str(row[k])) for k in (
            "album_id", "release_id", "disc_number", "track_number", "position", "number"
        ) if k in row and _valid(row[k]))
    return tuple(values)


def _secondary(row: dict, source: str) -> set[str]:
    """A shared ISBN or ISRC is only evidence for review."""
    hints = set()
    if source in ("google_books", "open_library"):
        info = row.get("volumeInfo")
        ids = info.get("industryIdentifiers") if isinstance(info, dict) else None
        candidates = [x.get("identifier") for x in ids if isinstance(x, dict)
                      and x.get("type") in ("ISBN_10", "ISBN_13")] if isinstance(ids, list) else []
        for key in ("isbn_10", "isbn_13"):
            value = row.get(key)
            candidates.extend(value if isinstance(value, list) else [value])
        for value in candidates:
            if isinstance(value, str):
                try:
                    hints.add(canonical_isbn(value))
                except DataValidationError:
                    continue
    if source in ("spotify", "musicbrainz"):
        codes = row.get("isrcs")
        for code in [row.get("isrc"), *(codes if isinstance(codes, list) else [])]:
            if isinstance(code, str) and re.fullmatch("[A-Z]{2}[A-Z0-9]{3}[0-9]{7}", code):
                hints.add(code)
    return hints


def plan(frames: Iterable[pd.DataFrame], source: str, category: str,
         *, dry_run: bool = False) -> Decision:
    """Scan once, then decide globally so later conflicts protect earlier rows."""
    start = perf_counter()
    if category not in RULES[source]:
        raise ValueError("Unsupported category")
    entries, hints = [], defaultdict(list)
    peak = nested = 0
    for frame in frames:
        if len(entries) + len(frame) > 10_000:
            raise ValueError("Sample exceeds 10000 rows")
        peak = max(peak, int(frame.memory_usage(deep=True).sum()))
        rows = frame.to_dict("records") if len(frame.columns) else ({} for _ in frame.index)
        for row in rows:
            pos = len(entries)
            key = _key(row, category)
            nested += _nested(row)
            for code in _secondary(row, source):
                hints[code].append((pos, row.get("id", row.get("key"))))
            payload = {k: v for k, v in row.items() if k not in ("page", "page_number")}
            entries.append((pos, _digest(key) if key else None, _digest(payload), _digest(row)))
    data = pd.DataFrame(entries, columns=["pos", "key", "payload", "raw"])
    if source == "imdb":
        # Reuse the extractor fingerprint as a partition, retaining SHA-256 for equality.
        data["partition"] = IMDbIndex._fingerprint(data[["payload"]], "IMDb-left--check")
    else:
        data["partition"] = 0
    valid = data.dropna(subset=["key"]).sort_values("pos")
    sizes = valid.key.value_counts()
    conflicts = valid.groupby("key").payload.transform("nunique") > 1
    ambiguous = {i for group in hints.values() if len({_freeze(k) for _, k in group}) > 1
                 for i, _ in group}
    review = set(data.index[data.key.isna()]) | set(valid.index[conflicts]) | ambiguous
    safe = valid.loc[~valid.index.isin(review)]
    first = safe.drop_duplicates(["key", "partition", "payload"])
    proposed = sorted(set(safe.index) - set(first.index))
    removed = [] if dry_run else proposed
    keep = sorted(set(data.index) - review - set(removed))
    n = len(data)
    if len(keep) + len(review) + len(removed) != n:
        raise RuntimeError("Inconsistent duplicate decisions")
    keys = KEYS.get(category, "id")
    if category in ("cast", "crew"):
        keys = "credit_id or " + keys
    report = dict(source=source, category=category, utc=datetime.now(UTC).isoformat(),
                  rows_before=n, rows_after=n-len(removed), retained=len(keep), review=len(review),
                  missing_id=n-len(valid), identical=int(data.raw.duplicated().sum()),
                  identity_repeats=int((sizes-1).sum()), conflicting_rows=int(conflicts.sum()),
                  conflicting_groups=int(valid.loc[conflicts, "key"].nunique()),
                  secondary_candidates=len(ambiguous), nested_repeats=nested,
                  proposed=len(proposed), removed=len(removed), dry_run=dry_run,
                  duplicate_pct=round(100 * (len(valid)-len(sizes)) / n, 4) if n else None,
                  keys=keys, rules=["first_equal_except_page", "review_all_conflicts",
                                    "preserve_snapshots_and_track_positions", "audit_nested_only"],
                  max_chunk_bytes=peak, index_bytes=int(data.memory_usage(deep=True).sum()),
                  seconds=round(perf_counter()-start, 6))
    return Decision(keep, sorted(review), removed, report)


def deduplicate(frame: pd.DataFrame, source: str, category: str,
                *, dry_run: bool = False) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Return accepted rows, unresolved originals and a content-free report."""
    result = plan([frame], source, category, dry_run=dry_run)
    return frame.iloc[result.keep].copy(), frame.iloc[result.review].copy(), result.report
