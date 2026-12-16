"""Read-only missing-data checks, with optional aggregate JSON output."""

import argparse
from collections import Counter
from datetime import UTC, datetime
from time import perf_counter
from uuid import uuid4

import pandas as pd

from etl.config import Config
from etl.transform.cleaning import RULES, clean
from etl.transform.profile_runner import CLIENTS, ERRORS, SOURCES, _samples
from etl.transform.profiling import bound, chunks
from etl.utils.file_utils import RawJSONStore
from etl.utils.logger import get_logger
from etl.utils.retry import RetryPolicy


def _tmdb(client, category):
    """Keep original availability lists and their explicit parent identifiers."""
    if category in (None, "movie", "cast", "crew"):
        ids = (438631, 157336, 238, 278) if category in (None, "movie") else (438631,)
        movies = [client.get_movie_details(i, append_to_response=("credits", "keywords", "videos"))
                  for i in ids]
        yield "movie", movies
        for key in ("cast", "crew"):
            yield key, [dict(row, movie_id=movie["id"]) for movie in movies
                        for row in movie["credits"][key]]
    for key, method in (("person", client.get_person_details),
                        ("filmography", client.get_person_movie_credits),
                        ("external_ids", client.get_person_external_ids)):
        if category in (None, key):
            yield key, method(137427)
    if category in (None, "regions", "providers"):
        result = client.get_movie_watch_providers(438631)
        regions = result["results"]
        yield "regions", [dict(row, country=k, movie_id=result.get("id"))
                          for k, row in regions.items()]
        yield "providers", [
            dict(row, movie_id=result.get("id"), country=k, option=option, link=region.get("link"))
            for k, region in regions.items() for option in ("flatrate", "rent", "buy", "free", "ads")
            for row in region.get(option, [])
        ]


def _summary(source, category, frames, dry_run):
    """Aggregate counters across chunks, never keeping individual rows."""
    start = perf_counter()
    fields, reasons, totals = {}, Counter(), Counter()
    before = after = 0
    rules = []
    for frame in frames:
        part = clean(frame, source, category, dry_run=dry_run).report
        rules = part["rules"]
        for name in ("rows_before", "rows_after", "retained", "review"):
            totals[name] += part[name]
        before = max(before, part["bytes_before"])
        after = max(after, part["bytes_after"])
        reasons.update(part["review_reasons"])
        for field, stats in part["fields"].items():
            group = fields.setdefault(field, dict(required=stats["required"], states=Counter()))
            group["states"].update(stats["states"])
            for key in ("before", "after", "standardized", "proposed", "nulls_before", "nulls_after"):
                group[key] = group.get(key, 0) + stats[key]
    n = totals["rows_before"]
    for group in fields.values():
        for key in ("before", "after"):
            group[key + "_pct"] = round(100 * group[key] / n, 4) if n else None
    if n != totals["retained"] + totals["review"] or n != totals["rows_after"]:
        raise RuntimeError("Row accounting mismatch.")
    return dict(source=source, category=category, fields=fields, dry_run=dry_run, rules=rules,
                utc=datetime.now(UTC).isoformat(), review_reasons=dict(reasons),
                max_chunk_bytes_before=before, max_chunk_bytes_after=after,
                seconds=round(perf_counter()-start, 5), **totals)


def run(source: str, category: str | None = None, *, limit: int = 1000,
        size: int = 500, live: bool = False, dry_run: bool = False,
        summarize=_summary) -> dict:
    """Use local files first. Limit per category. Live sampling never writes content."""
    bound(limit)
    bound(size)
    if source not in RULES or (category is not None and category not in RULES[source]):
        raise ValueError("Unsupported source/category.")
    if type(live) is not bool or type(dry_run) is not bool:
        raise ValueError("Invalid execution mode.")
    result = dict(source=source, attempts=0, reports=[], errors=[], scope="local_prefix")
    root = Config.RAW_DATA_DIR / source
    for kind in ([category] if category else RULES[source]):
        stem = "title." + kind if source == "imdb" else kind
        for ext in (".tsv.gz", ".tsv", ".csv", ".json"):
            path = root / (stem + ext)
            if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
                continue
            try:
                result["reports"].append(summarize(source, kind, chunks(path, limit, size), dry_run))
            except ERRORS as exc:
                result["errors"].append(type(exc).__name__)
            break
    if live and source in CLIENTS and not (result["reports"] or result["errors"]):
        cls, cap = CLIENTS[source]
        if source == "tmdb":
            cap = 8
        key = "max_attempts" if source in ("spotify", "musicbrainz") else "max_http_attempts"
        result["scope"] = "live_sample"
        try:
            with cls(**{key: cap}, retry_policy=RetryPolicy(max_retries=0)) as client:
                try:
                    samples = _tmdb(client, category) if source == "tmdb" else _samples(source, client)
                    for kind, data in samples:
                        if category and kind != category:
                            continue
                        rows = data[:limit] if isinstance(data, list) else [data]
                        parts = (pd.DataFrame(rows[i:i+size], dtype=object)
                                 for i in range(0, max(1, len(rows)), size))
                        result["reports"].append(summarize(source, kind, parts, dry_run))
                        if category:
                            break
                finally:
                    result["attempts"] = (client.http_attempts if hasattr(client, "http_attempts")
                                          else client.stats["attempts"] + client.stats["http_attempts"])
        except ERRORS as exc:
            code = getattr(exc, "status_code", None)
            result["errors"].append("restricted" if code in (401, 403) else type(exc).__name__)
    result["status"] = ("partial" if result["reports"] else "failed") if result["errors"] else (
        "unavailable" if not result["reports"] else "ok" if any(
            r["rows_before"] for r in result["reports"]) else "empty")
    get_logger(__name__).info("clean source=%s status=%s attempts=%d",
                              source, result["status"], result["attempts"])
    return result


def main(summarize=_summary, stage: str = "cleaning") -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("all", *SOURCES), default="all")
    parser.add_argument("--category")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--size", type=int, default=500)
    for flag in ("live", "dry-run", "json"):
        parser.add_argument("--" + flag, action="store_true")
    args = parser.parse_args()
    sources = SOURCES if args.source == "all" else (args.source,)
    selected = [s for s in sources if args.category is None or args.category in RULES[s]]
    if not selected:
        parser.error("Unsupported source/category.")
    results = [run(s, args.category, limit=args.limit, size=args.size,
                   live=args.live, dry_run=args.dry_run,
                   summarize=summarize) for s in selected]
    for result in results:
        print(result["source"], result["scope"], result["status"], result["attempts"], result["errors"])
        for r in result["reports"]:
            if stage != "cleaning":
                print({k: v for k, v in r.items() if isinstance(v, (int, float, bool)) or k == "category"})
                continue
            counts = [sum(field[k] for field in r["fields"].values())
                      for k in ("before", "after", "standardized")]
            print(r["category"], "rows", r["rows_before"], "review", r["review"],
                  "missing_before_after_standardized", counts, "bytes", r["max_chunk_bytes_after"],
                  "seconds", r["seconds"])
    if args.json:
        store = RawJSONStore(Config.PROCESSED_DATA_DIR / stage)
        print(store.write_json(f"summary_{uuid4().hex}.json", results))


if __name__ == "__main__":
    main()
