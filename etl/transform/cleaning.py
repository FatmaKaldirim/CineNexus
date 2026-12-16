"""Conservative missing-value rules for independent CineNexus source records."""

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from time import perf_counter

import numpy as np
import pandas as pd

# Only declared paths enter reports. Never copy arbitrary JSON keys or values.
RULES = {
    "imdb": {
        "basics": ("tconst titleType primaryTitle",
                   "originalTitle isAdult startYear endYear runtimeMinutes genres"),
        "ratings": ("tconst", "averageRating numVotes"),
    },
    "tmdb": {
        "movie": ("id title", "imdb_id original_title overview release_date runtime genres budget "
                  "revenue vote_average vote_count popularity production_countries "
                  "production_companies original_language poster_path backdrop_path "
                  "videos.results keywords.keywords"),
        "person": ("id name", "birthday deathday place_of_birth biography profile_path "
                   "movie_credits.cast movie_credits.crew external_ids imdb_id"),
        "cast": ("id name", "character movie_id profile_path"),
        "crew": ("id name", "job department movie_id profile_path"),
        "filmography": ("id", "cast crew"),
        "external_ids": ("id", "imdb_id wikidata_id"),
        "regions": ("movie_id country", "link flatrate rent buy ads free"),
        "providers": ("movie_id country provider_id provider_name", "logo_path option link"),
    },
    "open_library": {
        "work": ("key title", "authors first_publish_year first_publish_date description subjects covers"),
        "edition": ("key title", "authors works isbn_10 isbn_13 publish_date publishers "
                    "number_of_pages description subjects languages covers"),
    },
    "google_books": {
        "volume": ("id volumeInfo.title", "volumeInfo.authors volumeInfo.industryIdentifiers "
                   "volumeInfo.publishedDate volumeInfo.publisher volumeInfo.pageCount "
                   "volumeInfo.description volumeInfo.categories volumeInfo.language "
                   "volumeInfo.imageLinks volumeInfo.previewLink"),
    },
    "wikidata": {
        "bindings": ("item.value prop.value value.value", "value.datatype value.xml:lang"),
        "item": ("source_id", "data.label data.claims.P50 data.claims.P577 data.claims.P212 "
                 "data.claims.P957 data.claims.P648 data.claims.P675 data.claims.P144"),
    },
    "musicbrainz": {
        "release": ("id title", "date artist-credit release-group.id media cover-art-archive"),
        "release-group": ("id title", "artist-credit first-release-date secondary-types"),
        "artist": ("id name", "aliases"),
        "tracks": ("id title", "length artist-credit recording.id recording.title"),
        "recording": ("id title", "artist-credit length isrcs relations releases"),
    },
    "spotify": {
        "track": ("id name", "artists album_id album_name release_date duration_ms isrc "
                  "spotify_url album_url cover_url preview_url popularity"),
        "album": ("id name", "artists release_date cover_url spotify_url"),
        "artist": ("id name", "spotify_url"),
    },
}
RULES["spotify"]["track_candidates"] = RULES["spotify"]["track"]
ABSENT = object()
NULLS = {"absent", "unknown", "blank", "marker", "not_applicable", "not_provided",
         "api_failure", "restricted"}
NUMBER = set("budget revenue vote_average vote_count runtime popularity runtimeMinutes numVotes "
             "averageRating pageCount number_of_pages duration_ms length".split())


@dataclass
class CleaningResult:
    """Positional partition, retaining the full input order and original review rows."""

    frame: pd.DataFrame
    accepted: pd.DataFrame
    review: pd.DataFrame
    reasons: list[dict]
    report: dict


def _read(row: dict, path: str):
    if path in row:
        return row[path]
    value = row
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return ABSENT
        value = value[part]
    return value


def _write(frame: pd.DataFrame, pos: int, path: str) -> None:
    if path in frame:
        frame.iat[pos, frame.columns.get_loc(path)] = pd.NA
        return
    head, *parts = path.split(".")
    column = frame.columns.get_loc(head)
    root = deepcopy(frame.iat[pos, column])
    target = root
    for key in parts[:-1]:
        target = target[key]
    target[parts[-1]] = pd.NA
    frame.iat[pos, column] = root


def classify(value, source: str, field: str, row: dict) -> str:
    """Classify evidence without assuming an absent field means an API failure."""
    if isinstance(value, (list, dict)):
        return "empty_collection" if not value else "present"
    if value is ABSENT or (pd.api.types.is_scalar(value) and pd.isna(value)):
        if source == "imdb" and field == "endYear" and str(row.get("titleType")) == "movie":
            return "not_applicable"
        return "absent" if value is ABSENT else "unknown"
    if isinstance(value, str):
        if not value.strip():
            return "blank"
        if source == "imdb" and value == r"\N":
            return "marker"
    leaf = field.split(".")[-1]
    if leaf in NUMBER:
        if isinstance(value, (bool, np.bool_)):
            return "invalid"
        if isinstance(value, str) and value.strip().casefold() in ("unknown", "n/a", "null"):
            return "marker"
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError):
            return "invalid"
        if not np.isfinite(number) or number < 0:
            return "invalid"
        if number == 0:
            return "ambiguous_zero" if leaf in (
                "budget", "revenue", "pageCount", "number_of_pages", "runtime", "runtimeMinutes"
            ) else "zero"
    return "present"


def clean(frame: pd.DataFrame, source: str, category: str, *, dry_run: bool = False,
          evidence: dict[tuple[int, str], str] | None = None) -> CleaningResult:
    """Return a nullable copy and aggregate diagnostics. Evidence keys use row positions."""
    start = perf_counter()
    required, optional = RULES[source][category]
    required = required.split()
    fields = required + optional.split()
    if not frame.columns.is_unique:
        raise ValueError("Duplicate column names.")
    evidence = evidence or {}
    output = frame.copy(deep=True)
    counts = {k: Counter() for k in fields}
    after_missing = Counter()
    nulls_before, nulls_after = Counter(), Counter()
    reasons, positions, changes = [], [], Counter()
    names = list(frame.columns)
    records = frame.itertuples(index=False, name=None) if names else (() for _ in range(len(frame)))
    for pos, values in enumerate(records):
        row = dict(zip(names, values))
        problems = []
        for field in fields:
            path = field
            if field == "id" and source == "tmdb" and "id" not in names and "tmdb_id" in names:
                path = "tmdb_id"
            value = _read(row, path)
            reason = classify(value, source, field, row)
            hint = evidence.get((pos, field))
            if hint in ("api_failure", "restricted", "not_provided", "not_applicable") and reason in NULLS:
                reason = hint
            if reason == "empty_collection" and hint == "confirmed_empty":
                reason = hint
            if field in required and reason in ("empty_collection", "confirmed_empty"):
                reason = "invalid"
            if field in required and isinstance(value, (list, dict, bool, np.bool_)):
                reason = "invalid"
            if field in required and field in ("id", "movie_id", "provider_id") and source == "tmdb":
                if reason == "present" and (not str(value).removesuffix(".0").isdigit()
                                            or float(value) <= 0):
                    reason = "invalid"
            if field in required and reason == "present" and not (
                source == "tmdb" and field in ("id", "movie_id", "provider_id")
            ) and not isinstance(value, str):
                reason = "invalid"
            if field == "vote_average" and str(row.get("vote_count")) in ("0", "0.0"):
                counts[field]["no_votes"] += 1
            counts[field][reason] += 1
            if value is not ABSENT and pd.api.types.is_scalar(value) and pd.isna(value):
                nulls_before[field] += 1
            after = value
            if reason in ("blank", "marker"):
                changes[field] += 1
                if not dry_run:
                    _write(output, pos, path)
                    if path in output:
                        after = output.iat[pos, output.columns.get_loc(path)]
                    else:
                        root, child = path.split(".", 1)
                        after = _read(output.iat[pos, output.columns.get_loc(root)], child)
            if after is not ABSENT and pd.api.types.is_scalar(after) and pd.isna(after):
                nulls_after[field] += 1
            if classify(after, source, field, row) in NULLS:
                after_missing[field] += 1
            if field in required and (reason in NULLS or reason == "invalid"):
                problems.append(field + ":" + reason)
        if problems:
            positions.append(pos)
            reasons.append(dict(position=pos, issues=problems))
    n = len(frame)
    mask = np.ones(n, dtype=bool)
    mask[positions] = False
    fields_report = {}
    for field, counter in counts.items():
        missing = sum(counter[k] for k in NULLS)
        pct = round(100 * missing / n, 4) if n else None
        after_count = after_missing[field]
        fields_report[field] = dict(required=field in required, before=missing, after=after_count,
                                    nulls_before=nulls_before[field], nulls_after=nulls_after[field],
                                    before_pct=pct, states=dict(counter),
                                    after_pct=round(100 * after_count / n, 4) if n else None,
                                    proposed=changes[field], standardized=0 if dry_run else changes[field])
    report = dict(source=source, category=category, utc=datetime.now(UTC).isoformat(),
                  dry_run=dry_run, rows_before=n, rows_after=len(output), retained=int(mask.sum()),
                  review=len(positions), fields=fields_report,
                  review_reasons=dict(Counter(x for r in reasons for x in r["issues"])),
                  rules=["preserve_unknown", "nullable_markers", "review_required", "no_imputation"],
                  bytes_before=int(frame.memory_usage(deep=True).sum()),
                  bytes_after=int(output.memory_usage(deep=True).sum()),
                  seconds=round(perf_counter() - start, 6))
    return CleaningResult(output, output.iloc[mask].copy(), frame.iloc[positions].copy(),
                          reasons, report)
