"""Bounded movie lookup. Only aggregate evidence may be written."""

import argparse
import json
from datetime import UTC, datetime
from time import perf_counter
from uuid import uuid4

from etl.clients.tmdb_client import TMDbClient
from etl.config import Config
from etl.extract.imdb_extractor import IMDbExtractor
from etl.transform.matching import evidence, records
from etl.transform.merging import merge_movies
from etl.utils.exceptions import CineNexusError
from etl.utils.file_utils import RawJSONStore
from etl.utils.retry import RetryPolicy

SAMPLE = (157336, 438631, 278, 238)


def fetch(ids, sections, *, people=()):
    """Collect each selected film once with no automatic retries."""
    rows, errors, filmographies = [], [], {}
    ids = list(dict.fromkeys(ids))
    if not 1 <= len(ids) <= 10 or len(people) > 3:
        raise ValueError("Invalid live budget")
    with TMDbClient(max_http_attempts=len(ids)+len(people),
                    retry_policy=RetryPolicy(max_retries=0)) as client:
        for mid in ids:
            try:
                data = client.get_movie_details(mid, append_to_response=sections)
                rows.append(dict(data, fetched_at=datetime.now(UTC).isoformat()))
            except CineNexusError as exc:
                errors.append(type(exc).__name__)
        for pid in dict.fromkeys(people):
            try:
                filmographies[pid] = client.get_person_movie_credits(pid)
            except CineNexusError as exc:
                errors.append(type(exc).__name__)
        return rows, filmographies, dict(attempts=client.http_attempts, errors=errors)


def local_movies(limit: int):
    """Read the existing local sample if available, never create an API cache."""
    path = Config.RAW_DATA_DIR / "tmdb" / "movie.json"
    if not path.is_file():
        return []
    if path.stat().st_size > 8_000_000 or not path.resolve().is_relative_to(Config.RAW_DATA_DIR.resolve()):
        raise ValueError("Invalid local sample")
    return records(json.loads(path.read_text(encoding="utf-8-sig")))[:limit]


def run(rows, *, extractor=None, find_results=None, include_imdb=False):
    """One lookup across both local archives, independent of movie count."""
    start = perf_counter()
    rows = records(rows)
    keys = list(dict.fromkeys(k for row in rows if (k := evidence(row, find_results or {})[0])))
    data = (extractor or IMDbExtractor()).get_movies_by_imdb_ids(keys) if keys else {}
    result = merge_movies(rows, data.get("records", []), find_results=find_results,
                          include_imdb=include_imdb)
    stats = data.get("summary", {})
    result["report"].update(lookup_ids=len(keys), archive={k: stats.get(k) for k in (
        "basics_rows_read", "ratings_rows_read", "peak_chunk_dataframe_bytes", "duration_seconds")},
        elapsed=round(perf_counter()-start, 6))
    return result


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--movie-id", type=int, action="append")
    parser.add_argument("--limit", type=int, default=4)
    for name in ("live", "dry-run", "json"):
        parser.add_argument("--"+name, action="store_true")
    args = parser.parse_args()
    if not 1 <= args.limit <= 10 or any(i <= 0 for i in args.movie_id or []):
        parser.error("Limit 1..10, positive IDs only.")
    return args


def publish(report, args, stage):
    print(json.dumps(report, ensure_ascii=False))
    if args.json and not args.dry_run:
        store = RawJSONStore(Config.PROCESSED_DATA_DIR / stage)
        print(store.write_json(f"summary_{uuid4().hex}.json", report))


def main():
    args = options()
    if args.live:
        rows, _, meta = fetch((args.movie_id or SAMPLE)[:args.limit], ("external_ids", "keywords", "videos"))
    else:
        rows = [r for r in local_movies(10000) if not args.movie_id or r.get("id") in args.movie_id][:args.limit]
        meta = dict(attempts=0, errors=[])
    report = run(rows)["report"]
    publish(dict(report, **meta, available=bool(rows)), args, "matching")


if __name__ == "__main__":
    main()
