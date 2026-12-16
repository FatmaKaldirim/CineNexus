"""Bounded credits and optional person-side checks on an in-memory catalogue."""

from itertools import islice
from time import perf_counter

import pandas as pd

from etl.transform.matching import records

from etl.transform.matching_runner import fetch, local_movies, options, publish, run as catalogue
from etl.transform.merging import merge_movies
from etl.transform.relationships import build_relationships
from etl.utils.exceptions import CineNexusError

SAMPLE = (157336, 27205, 438631, 155)


def run(*, ids=(), limit=4, live=False, people=(), rows=None, chunk_size=100):
    """Keep validated credits available when local ratings or optional profiles fail."""
    start = perf_counter()
    if type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError("Limit must be 1..10")
    meta = dict(attempts=0, errors=[])
    filmographies = {}
    if rows is None and live:
        rows, filmographies, meta = fetch((ids or SAMPLE)[:limit], ("credits",), people=people)
    elif rows is None:
        rows = [r for r in local_movies(10000) if not ids or r.get("id") in ids][:limit]
    else:
        if isinstance(rows, (dict, pd.DataFrame)):
            rows = records(rows)
        rows = list(islice((r for r in rows if not ids or r.get("id", r.get("tmdb_id")) in ids), limit))
    try:
        result = catalogue(rows)
    except (OSError, CineNexusError) as exc:
        meta["errors"].append(type(exc).__name__)
        result = merge_movies(rows, [])
    # Preserve invalid child evidence even when a nested field failed normalization.
    for movie in result["movies"]:
        raw = movie["sources"]["tmdb"]
        movie["credits"] = raw.get("credits")
        movie["fetched_at"] = raw.get("fetched_at")
    graph = build_relationships(result["movies"], filmographies=filmographies, chunk_size=chunk_size)
    graph["report"].update(**meta, matching=result["report"], filmographies=len(filmographies),
                           available=bool(result["movies"]), elapsed=round(perf_counter()-start, 6))
    return graph


if __name__ == "__main__":
    args = options()
    graph = run(ids=args.movie_id or (), limit=args.limit, live=args.live)
    publish(graph["report"], args, "relationships")
