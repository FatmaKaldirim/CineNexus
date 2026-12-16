"""In-memory TMDb availability observations with explicit regional provenance."""

import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from itertools import islice
from time import perf_counter
from urllib.parse import urlsplit

import pandas as pd

from etl.clients.tmdb_client import _IMAGE, is_tmdb_id
from etl.transform.matching import records, title_id
from etl.transform.normalization import country, reference
from etl.utils.exceptions import CineNexusError

OPTIONS = {
    "flatrate": ("subscription", "Abonelik"),
    "rent": ("rental", "Kiralama"),
    "buy": ("purchase", "Satın alma"),
    "free": ("free", "Ücretsiz"),
    "ads": ("ad_supported", "Reklam destekli"),
}
ATTRIBUTION = {
    "source": "TMDB", "availability": "JustWatch",
    "notice": "This product uses the TMDB API but is not endorsed or certified by TMDB.",
}
SUCCESS = {"available", "no_offers_found"}
ERRORS = {"api_error", "api_access_restricted", "unknown", "invalid_provider_data"}


def _utc(value) -> str | None:
    """Reject timezone-free timestamps rather than silently assuming UTC."""
    if value is None:
        return None
    try:
        dt = datetime.fromisoformat(str(value))
        if dt.tzinfo:
            return dt.astimezone(UTC).isoformat(timespec="microseconds")
    except (ValueError, OverflowError):
        pass
    return None


def _region(value) -> str | None:
    try:
        return country(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _key(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def watch_url(value: object, mid: int, region: str) -> str | None:
    """Accept only a TMDb watch page for this movie and region."""
    try:
        url = urlsplit(reference(value, "tmdb"))
        if (url.netloc in ("www.themoviedb.org", "themoviedb.org")
                and re.fullmatch(rf"/movie/{mid}(?:-[\w-]+)?/watch/?", url.path)
                and url.query in ("", "locale="+region, "region="+region)):
            return value
    except (ValueError, TypeError):
        pass
    return None


def _priority(value):
    return value if type(value) is int and value >= 0 else None


def _profile(row: dict, profiles: dict, stats: Counter, image_builder=None) -> dict:
    pid = row["provider_id"]
    raw = row.get("provider_name")
    name = raw.strip() if isinstance(raw, str) and raw.strip() and raw.isprintable() else None
    path = row.get("logo_path")
    logo = None
    if not path:
        stats["missing_logos"] += 1
    elif not isinstance(path, str) or not _IMAGE.fullmatch(path):
        stats["invalid_logos"] += 1
        path = None
    elif image_builder:
        try:
            built = image_builder(path, size="original")
            if urlsplit(reference(built, "tmdb")).netloc == "image.tmdb.org":
                logo = built
        except (CineNexusError, ValueError, TypeError):
            stats["invalid_logos"] += 1
    profile = profiles.setdefault(pid, dict(
        provider_id=pid, provider_ref=f"provider:tmdb:{pid}", provider_name=name,
        original_name=raw if name else None, names=[], logo_path=path, logo_url=logo,
        display_priority=_priority(row.get("display_priority")), display_priorities={},
        regions=[], source="tmdb", official_url=None, review=False))
    if name and name not in profile["names"]:
        profile["names"].append(name)
        if profile["provider_name"] is None:
            profile.update(provider_name=name, original_name=raw)
        if len(profile["names"]) > 1:
            profile["review"] = True
    priorities = row.get("display_priorities")
    if isinstance(priorities, dict):
        for code, value in priorities.items():
            if _region(code) and _priority(value) is not None:
                profile["display_priorities"][_region(code)] = value
    return dict(provider_id=pid, provider_ref=profile["provider_ref"], provider_name=name,
                logo_path=path, logo_url=logo)


def _movie(row: dict) -> tuple:
    """Accept merged movies, detail dictionaries and extractor envelopes."""
    data = row.get("data") or {}
    detail = data.get("details", {}) if isinstance(data, dict) else {}
    mid = row.get("tmdb_id", row.get("id", row.get("source_id", detail.get("id"))))
    source = (row.get("sources") or {}).get("tmdb") or {}
    payload = None
    for part in (row, data, source, detail):
        if isinstance(part, dict):
            for field in ("watch_providers", "watch/providers"):
                if field in part:
                    payload = part[field]
                    break
            if payload is not None:
                break
    if payload is None and "results" in row:
        payload = row
    if (not is_tmdb_id(mid) or row.get("id", mid) != mid or detail.get("id", mid) != mid
            or row.get("movie_id", f"film:tmdb:{mid}") != f"film:tmdb:{mid}"):
        return None, None
    return mid, payload


def _regions(payload, mid, requested, supported, error, stats):
    """An absent region, an empty offer list and a failed request are distinct."""
    results = {}
    status = error if error in ERRORS else None
    if not status:
        if payload is None:
            status = "missing_provider_data"
        elif (not isinstance(payload, dict) or not is_tmdb_id(payload.get("id", mid))
              or payload.get("id", mid) != mid or not isinstance(payload.get("results"), dict)):
            status = "invalid_provider_data"
        else:
            for code, value in payload["results"].items():
                key = _region(code)
                if not key:
                    stats["invalid_regions"] += 1
                elif key in results:
                    results[key] = None
                else:
                    results[key] = value
    for code in sorted(set(results) | set(requested)):
        reason = status
        if not reason and supported is not None and code not in supported:
            reason = "conflicting_availability" if code in results else "unsupported_region"
        if not reason and code not in results:
            reason = "region_not_listed"
        if not reason and not isinstance(results[code], dict):
            reason = "invalid_provider_data"
        yield code, reason, results.get(code)


def _groups(row, mid, payload, requested, supported, observations, stats, review):
    """Generate only nonempty offer lists while retaining zero-offer observations."""
    fetched = _utc(row.get("fetched_at"))
    observed = _utc(row.get("observed_at", row.get("fetched_at")))
    updated = _utc(row.get("source_updated_at"))
    for code, reason, block in _regions(payload, mid, requested, supported,
                                        row.get("error_status"), stats):
        oid = _key(mid, code, observed, row.get("observation_id"), reason)
        block = block if isinstance(block, dict) else {}
        url = watch_url(block.get("link"), mid, code)
        if "link" in block and not url:
            stats["invalid_urls"] += 1
        obs = dict(observation_id=oid, movie_id=f"film:tmdb:{mid}", tmdb_id=mid,
                   imdb_id=row.get("imdb_id") if title_id(row.get("imdb_id")) else None,
                   region=code, observed_at=observed, fetched_at=fetched, source_updated_at=updated,
                   source="tmdb", watch_url=url, status=reason, quality=[], evidence=[],
                   last_verified_at=None, current=False)
        old = observations.get(oid)
        signature = _key(block)
        if old and old["_signature"] != signature:
            old["status"] = "conflicting_availability"
            stats["conflicting_snapshots"] += 1
            review.append(("conflicting_snapshot", oid, block))
            continue
        if old:
            stats["duplicate_snapshots"] += 1
        obs["_signature"] = signature
        observations[oid] = obs
        if reason:
            continue
        if row.get("observed_at", row.get("fetched_at")) and observed is None:
            obs["quality"].append("invalid_time")
        if "link" in block and not url:
            obs["quality"].append("invalid_url")
        for key, items in block.items():
            if key == "link":
                continue
            if key not in OPTIONS:
                stats["unknown_options"] += 1
                review.append(("unknown_option", oid, key, items))
                obs["quality"].append("unknown_option")
            elif not isinstance(items, list):
                obs["quality"].append("invalid_list")
            else:
                obs["evidence"].append(key)
                if items:
                    yield dict(oid=oid, option=key, item=items)
        if not obs["evidence"]:
            obs["status"] = ("invalid_provider_data" if "invalid_list" in obs["quality"]
                             else "unknown" if "unknown_option" in obs["quality"]
                             else "missing_provider_data")


def match_providers(movies, *, regions=("TR",), supported=None, providers=(), chunk_size=50,
                    image_builder=None, max_age_days=None, as_of=None) -> dict:
    """Process a stream of movie snapshots. Keep history separate from latest good evidence."""
    start = perf_counter()
    if type(chunk_size) is not int or not 1 <= chunk_size <= 1000:
        raise ValueError("Invalid chunk size")
    if max_age_days is not None and (type(max_age_days) is not int or not 0 <= max_age_days <= 36500):
        raise ValueError("Invalid freshness period")
    now = datetime.now(UTC) if as_of is None else datetime.fromisoformat(_utc(as_of) or "")
    requested = {country(c) for c in ([regions] if isinstance(regions, str) else regions)}
    stats, profiles, areas, observations = Counter(), {}, {}, {}
    review, edges, blocked, films = [], {}, set(), set()
    if supported is not None:
        for entry in supported:
            entry = entry if isinstance(entry, dict) else {"iso_3166_1": entry}
            code = _region(entry.get("iso_3166_1"))
            if code:
                areas[code] = dict(region=code, supported=True, english_name=entry.get("english_name"),
                                   native_name=entry.get("native_name"))
            else:
                stats["invalid_regions"] += 1
    known = set(areas) if supported is not None else None
    for entry in providers:
        if isinstance(entry, dict) and is_tmdb_id(entry.get("provider_id")):
            _profile(entry, profiles, stats, image_builder)
        else:
            stats["invalid_catalogue_providers"] += 1
    stream = iter(records(movies) if isinstance(movies, (pd.DataFrame,dict)) else movies)
    peak = 0
    while batch := list(islice(stream, chunk_size)):
        groups = []
        for row in batch:
            stats["input_rows"] += 1
            mid, payload = _movie(row) if isinstance(row,dict) else (None,None)
            if not mid:
                stats["invalid_movies"] += 1
                review.append(("invalid_movie", stats["input_rows"]-1))
                continue
            films.add(mid)
            groups.extend(_groups(row, mid, payload, requested, known, observations, stats, review))
        if not groups:
            continue
        frame = pd.DataFrame(groups, dtype=object).explode("item", ignore_index=True)
        peak = max(peak, int(frame.memory_usage(deep=True).sum()))
        for oid, option, item in frame.itertuples(index=False, name=None):
            stats["input_offers"] += 1
            obs = observations[oid]
            pid = item.get("provider_id") if isinstance(item, dict) else None
            if not is_tmdb_id(pid):
                reason = "missing_provider_id" if pid is None else "invalid_provider_id"
                stats[reason] += 1
                obs["quality"].append(reason)
                review.append((reason, oid, option, item))
                continue
            fields = _profile(item, profiles, stats, image_builder)
            code = obs["region"]
            profile = profiles[pid]
            if code not in profile["regions"]:
                profile["regions"].append(code)
            priority = profile["display_priorities"].get(code, _priority(item.get("display_priority")))
            rid = _key(obs["tmdb_id"], code, pid, option)
            key = (oid, rid)
            edge = dict(**fields, relationship_id=rid, observation_id=oid,
                        access_type=option, option=OPTIONS[option][0], label=OPTIONS[option][1],
                        display_priority=priority, direct_url=None, official_url=None,
                        link_type="tmdb_watch" if obs["watch_url"] else None)
            if key in blocked:
                stats["conflicting_offers"] += 1
                review.append(("conflict", edge))
            elif key in edges:
                if edges[key] == edge:
                    stats["duplicates"] += 1
                else:
                    stats["conflicting_offers"] += 2
                    review.extend([("conflict", edges.pop(key)), ("conflict", edge)])
                    blocked.add(key)
                    obs["quality"].append("conflict")
            else:
                edges[key] = edge
    totals = Counter(oid for oid, _ in edges)
    latest = {}
    for oid, obs in observations.items():
        obs.pop("_signature")
        code = obs["region"]
        areas.setdefault(code, dict(region=code, supported=False if known is not None else None))
        if not obs["status"]:
            if totals[oid]:
                obs["status"] = "available"
            elif "conflict" in obs["quality"]:
                obs["status"] = "conflicting_availability"
            elif obs["quality"]:
                obs["status"] = "invalid_provider_data"
            else:
                obs["status"] = "no_offers_found"
        status = obs["status"]
        obs["review"] = bool(obs["quality"]) or status not in SUCCESS
        if status in SUCCESS:
            stamp = obs["observed_at"]
            obs["last_verified_at"] = stamp
            key = (obs["tmdb_id"], code)
            if key not in latest or (stamp or "") > (latest[key]["observed_at"] or ""):
                latest[key] = obs
            if max_age_days is not None and stamp and now-datetime.fromisoformat(stamp) > timedelta(days=max_age_days):
                obs["status"] = "stale_observation"
                obs["review"] = True
    for obs in latest.values():
        obs["current"] = obs["status"] in SUCCESS
    offers = []
    for (oid, _), edge in edges.items():
        obs = observations[oid]
        edge.update(obs)
        edge["review"] = obs["review"] or profiles[edge["provider_id"]]["review"] or not edge["provider_name"]
        offers.append(edge)
    valid = [e for e in offers if e["current"] and e["status"] == "available"]
    stats.update({k:0 for k in ("input_rows","input_offers","invalid_movies","missing_provider_id",
        "invalid_provider_id","duplicates","conflicting_offers","invalid_regions","invalid_urls",
        "invalid_logos","missing_logos","unknown_options","duplicate_snapshots","conflicting_snapshots")})
    if stats["input_offers"] != len(offers)+sum(stats[k] for k in (
            "missing_provider_id","invalid_provider_id","duplicates","conflicting_offers")):
        raise RuntimeError("Unbalanced offer counts")
    counts = Counter(x["access_type"] for x in valid)
    statuses = Counter(o["status"] for o in observations.values())
    ids = {x["tmdb_id"] for x in valid}
    table = pd.DataFrame(offers)
    report = dict(utc=now.isoformat(), films=len(films), regions=len({o["region"] for o in observations.values()}),
        providers=len({x["provider_id"] for x in valid}), profiles=len(profiles),
        movies_with_offers=len(ids), tr_films=len({x["tmdb_id"] for x in valid if x["region"]=="TR"}),
        current_offers=len(valid), all_offers=len(offers), observations=len(observations),
        options={k:counts[k] for k in OPTIONS}, statuses=dict(statuses),
        provider_conflicts=sum(p["review"] for p in profiles.values()), **stats,
        denominator="unique_valid_movie_ids", coverage_pct=100*len(ids)/len(films) if films else None,
        frame_bytes=int(table.memory_usage(deep=True).sum()), max_chunk_bytes=peak,
        seconds=round(perf_counter()-start,6))
    return dict(providers=profiles, regions=areas, offers=offers, observations=list(observations.values()),
                attribution=ATTRIBUTION.copy(), review=review, report=report)


def query(graph, *, movie=None, region="TR", provider_ids=None, option=None, period="current",
          review=None, observations=False, films_only=False) -> list:
    """Filter offers or observations. Use region=None for all countries."""
    if period not in ("current","history","all"):
        raise ValueError("Unknown period")
    code = country(region) if region is not None else None
    rows = graph["observations" if observations else "offers"]
    selected = [r for r in rows if (movie is None or r["tmdb_id"] == movie)
                and (not code or r["region"] == code)
                and (provider_ids is None or r.get("provider_id") in provider_ids)
                and (not option or option in (r.get("option"),r.get("access_type")))
                and (period == "all" or r["current"] == (period == "current"))
                and (review is None or r["review"] == review)]
    selected.sort(key=lambda r: (r["region"], r.get("display_priority") is None,
                                 r.get("display_priority"), r.get("provider_id")))
    return list(dict.fromkeys(r["movie_id"] for r in selected)) if films_only else selected
