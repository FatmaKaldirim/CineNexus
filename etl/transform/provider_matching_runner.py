"""Run offline by default. Write aggregate metrics only on explicit request."""

import argparse
from collections import Counter
from datetime import UTC, datetime
from itertools import islice
from time import perf_counter

import pandas as pd

from etl.clients.tmdb_client import TMDbClient, is_tmdb_id
from etl.transform.matching import records
from etl.transform.matching_runner import local_movies, publish, run as catalogue
from etl.transform.merging import merge_movies
from etl.transform.normalization import country
from etl.transform.provider_matching import _movie, match_providers, query
from etl.utils.exceptions import APIResponseError, CineNexusError
from etl.utils.logger import get_logger
from etl.utils.retry import RetryPolicy

SAMPLE = (157336, 27205, 438631, 155, 238, 278, 98, 120, 603, 550)


def _live(client, selected, rows, region, budget):
    """Use one all-country availability lookup per distinct film ID."""
    errors = Counter()
    stopped = None
    start = client.http_attempts
    retries = client.http_retries

    def request(method, *args, **kwargs):
        nonlocal stopped
        if stopped or client.http_attempts-start >= budget:
            errors["skipped"] += 1
            return None, "unknown"
        try:
            return method(*args, **kwargs), None
        except CineNexusError as exc:
            code = getattr(exc, "status_code", None)
            status = ("api_access_restricted" if code in (401, 403, 429) else
                      "invalid_provider_data" if isinstance(exc, APIResponseError) else "api_error")
            errors[status] += 1
            if code in (401, 403, 429) or getattr(exc, "retry_after", None):
                stopped = status
            get_logger(__name__).warning("Provider lookup failed status=%s code=%s", status, code)
            return None, status

    regions, _ = request(client.get_watch_provider_regions)
    providers, _ = request(client.get_movie_provider_list, region=region)
    supported = regions["results"] if regions else None
    profiles = providers["results"] if providers else []
    if rows is None:
        details = []
        for mid in selected:
            payload, _ = request(client.get_movie_details, mid)
            details.append(payload or {"id": mid})
        try:
            rows = catalogue(details)["movies"]
        except (CineNexusError, OSError) as exc:
            errors["imdb_lookup"] += 1
            get_logger(__name__).warning("IMDb unavailable error=%s", type(exc).__name__)
            rows = merge_movies(details, [])["movies"]
    observations, cache = [], {}
    for row in rows:
        mid, existing = _movie(row)
        if not mid or existing is not None:
            observations.append(row)
            continue
        if mid not in cache:
            payload, error = request(client.get_movie_watch_providers, mid)
            cache[mid] = (payload, error, datetime.now(UTC).isoformat())
        payload, error, when = cache[mid]
        observations.append(dict(row, watch_providers=payload, error_status=error, fetched_at=when,
                                 observed_at=when))
    return observations, supported, profiles, dict(
        http_attempts=client.http_attempts-start, retries=client.http_retries-retries,
        errors=dict(errors), requested_movies=len(cache), stopped=stopped)


def run(*, rows=None, ids=(), limit=10, region="TR", all_regions=False, live=False,
        budget=24, chunk_size=10, max_age_days=None, client=None) -> dict:
    """Run from an injected sample, local movie.json or bounded TMDb verification."""
    start = perf_counter()
    region = country(region)
    if type(limit) is not int or not 1 <= limit <= 10000:
        raise ValueError("Invalid film limit")
    if type(budget) is not int or not 1 <= budget <= 24:
        raise ValueError("Invalid request budget")
    if not all(is_tmdb_id(i) for i in ids):
        raise ValueError("Invalid movie ID")
    selected = list(dict.fromkeys(ids or SAMPLE))[:limit]
    if rows is None and not live:
        rows = local_movies(10000)
    if rows is not None:
        if isinstance(rows, (dict, pd.DataFrame)):
            rows = records(rows)
        rows = list(islice((r for r in rows if not ids or _movie(r)[0] in selected), limit))
    if live and client is None:
        with TMDbClient(max_http_attempts=budget, retry_policy=RetryPolicy(max_retries=1)) as owned:
            return run(rows=rows, ids=ids, limit=limit, region=region, all_regions=all_regions,
                       live=True, budget=budget, chunk_size=chunk_size, max_age_days=max_age_days,
                       client=owned)
    meta = dict(http_attempts=0, retries=0, errors={})
    supported, profiles = None, []
    if live:
        rows, supported, profiles, meta = _live(client, selected, rows, region, budget)
    graph = match_providers(rows, regions=[region], supported=supported, providers=profiles,
                            chunk_size=chunk_size, max_age_days=max_age_days,
                            image_builder=client.build_image_url if live else None)
    graph["titles"] = {_movie(r)[0]: r.get("title") for r in rows if isinstance(r, dict)}
    graph["selection"] = query(graph, region=None if all_regions else region)
    graph["report"].update(**meta, live=live, selected_region="all" if all_regions else region,
                           selected_offers=len(graph["selection"]), budget=budget if live else 0,
                           elapsed=round(perf_counter()-start, 5))
    return graph


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["tmdb"], default="tmdb")
    parser.add_argument("--movie-id", type=int, action="append")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--region", default="TR")
    parser.add_argument("--budget", type=int, default=24)
    parser.add_argument("--chunk-size", type=int, default=10)
    parser.add_argument("--max-age-days", type=int)
    for name in ("live", "dry-run", "json", "all-regions"):
        parser.add_argument("--"+name, action="store_true")
    args = parser.parse_args()
    graph = run(ids=args.movie_id or [], limit=args.limit, region=args.region,
                all_regions=args.all_regions, live=args.live, budget=args.budget,
                chunk_size=args.chunk_size, max_age_days=args.max_age_days)
    publish(graph["report"], args, "provider_matching")


if __name__ == "__main__":
    main()
