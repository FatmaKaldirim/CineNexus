"""Construct an in-memory TMDb-led catalogue with field-level provenance."""

from collections import Counter
from copy import deepcopy
from time import perf_counter

import pandas as pd

from etl.clients.tmdb_client import is_tmdb_id
from etl.transform.matching import TRUSTED, match_movies
from etl.transform.normalization import normalize

SHARED = {"title": "primaryTitle", "original_title": "originalTitle", "release_year": "start_year",
          "runtime_minutes": "runtime_minutes", "genres": "genres", "adult": "is_adult"}
TMDB = ("overview tagline release_date original_language production_countries production_companies "
        "budget revenue currency tmdb_rating tmdb_vote_count popularity poster_path backdrop_path "
        "keywords videos belongs_to_collection external_ids credits budget_zero_unconfirmed "
        "revenue_zero_unconfirmed").split()


def _typed(rows, source):
    """Use existing nullable rules, preserving positional indices and raw evidence."""
    result = normalize(pd.DataFrame(rows, dtype=object), source, "movie" if source == "tmdb" else "basics")
    frame = result.frame.astype(object)
    issues = {}
    for i, field, reason in result.issues:
        issues.setdefault(i, []).append((field, reason))
    return frame.where(frame.notna(), None).to_dict("records"), issues


def _same(field, a, b):
    if field == "genres" and isinstance(a, list) and isinstance(b, list):
        def names(items):
            return {str(x.get("name") if isinstance(x, dict) else x).casefold() for x in items}
        return names(a) == names(b)
    return a == b


def merge_movies(tmdb, imdb, *, find_results=None, include_imdb=False) -> dict:
    """Keep unresolved identities in review. IMDb-only inclusion is opt-in."""
    start = perf_counter()
    batch = match_movies(tmdb, imdb, find_results=find_results)
    left, li = _typed(batch["tmdb"], "tmdb")
    right, ri = _typed(batch["imdb"], "imdb")
    movies, review, conflicts = [], [], Counter()
    counts = Counter(d["tmdb_id"] for d in batch["decisions"] if is_tmdb_id(d["tmdb_id"]))
    for d in batch["decisions"] + (batch["unused"] if include_imdb else []):
        only = "tmdb_id" not in d
        mid = d.get("tmdb_id")
        if (only and (d["status"] != "unmatched_imdb" or
                      right[d["position"]].get("titleType") not in (None, "movie", "tvMovie"))) or (
                not only and (not is_tmdb_id(mid) or counts[mid] != 1)):
            review.append(d)
            continue
        i = None if only else d["position"]
        j = d["position"] if only else d["imdb_position"]
        a = left[i] if i is not None else {}
        b = right[j] if j is not None else {}
        if not only and j is not None and d["status"] not in TRUSTED:
            raise RuntimeError("Unverified join")
        key = d["imdb_id"] if d["status"] not in ("ambiguous_match", "conflicting_match") else None
        movie = {k: a.get(k) for k in TMDB}
        movie.update(movie_id=f"film:tmdb:{mid}" if mid else f"film:imdb:{key}",
                     tmdb_id=mid, imdb_id=key, imdb_rating=b.get("imdb_rating"),
                     imdb_vote_count=b.get("imdb_vote_count"), title_type=b.get("titleType"),
                     match=d, sources={"tmdb": batch["tmdb"][i] if i is not None else None,
                                       "imdb": batch["imdb"][j] if j is not None else None},
                     issues={"tmdb": li.get(i, []), "imdb": ri.get(j, [])},
                     selected={}, conflicts={})
        for field, alt in SHARED.items():
            x, y = a.get(field), b.get(alt)
            if field == "runtime_minutes":
                if x == 0 or y == 0:
                    movie["issues"]["runtime"] = "unknown_zero"
                x, y = x or None, y or None
            movie[field] = x if x is not None else y
            movie["selected"][field] = "tmdb" if x is not None else "imdb" if y is not None else None
            if x is not None and y is not None and not _same(field, x, y):
                conflicts[field] += 1
                movie["conflicts"][field] = dict(tmdb=x, imdb=y, rule="tmdb_first")
        movie["runtime"] = movie["runtime_minutes"]
        movies.append(movie)
    for field in ("movie_id", "tmdb_id", "imdb_id"):
        ids = [m[field] for m in movies if m[field] is not None]
        if len(ids) != len(set(ids)):
            raise RuntimeError("Duplicate catalogue key")
    if len(movies)+len(review) != len(left)+(len(batch["unused"]) if include_imdb else 0):
        raise RuntimeError("Lost catalogue row")
    report = dict(batch["report"], catalogue=len(movies), field_conflicts=dict(conflicts),
                  review_only=len(review), preserved_unmatched=sum(
                      m["match"]["status"] not in TRUSTED for m in movies),
                  invalid_fields=sum(len(v) for v in (*li.values(), *ri.values())),
                  total_seconds=round(perf_counter()-start, 6))
    return dict(movies=deepcopy(movies), review=review, matches=batch, report=report)
