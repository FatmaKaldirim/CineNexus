"""Classify source identities without ever joining nulls or multiplying movies."""

import re
from collections import Counter, defaultdict
from datetime import UTC, datetime
from time import perf_counter

import pandas as pd

from etl.clients.tmdb_client import is_tmdb_id

TRUSTED = {"exact_match", "verified_external_id_match"}
STATUSES = (*sorted(TRUSTED), "candidate_match", "unmatched_tmdb", "unmatched_imdb",
            "missing_identifier", "invalid_identifier", "ambiguous_match", "conflicting_match")


def title_id(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch("tt[0-9]{7,}", value))


def records(data) -> list[dict]:
    """Accept a single record, a frame or an iterable of records."""
    if isinstance(data, pd.DataFrame):
        return data.astype(object).where(data.notna(), None).to_dict("records")
    return [data] if isinstance(data, dict) else list(data)


def evidence(row: dict, find: dict) -> tuple:
    """Use only a unique movie result from a supplied TMDb find response."""
    mid = row.get("tmdb_id", row.get("id"))
    external = row.get("external_ids") or {}
    if not is_tmdb_id(mid) or not isinstance(external, dict):
        return None, "invalid_identifier", {}
    if row.get("id", mid) != mid or external.get("id", mid) != mid:
        return None, "conflicting_match", {}
    claims = {"imdb_id": row.get("imdb_id"), "external_ids": external.get("imdb_id")}
    for imdb, result in find.items():
        hits = result.get("movie_results", [])
        if any(isinstance(hit, dict) and is_tmdb_id(hit.get("id")) and hit["id"] == mid for hit in hits):
            if len(hits) != 1:
                return None, "ambiguous_match", claims
            claims["find_"+str(imdb)] = imdb
    claims = {k: v for k, v in claims.items() if v is not None and v != ""}
    if not claims:
        return None, "missing_identifier", {}
    if not all(map(title_id, claims.values())):
        return None, "invalid_identifier", claims
    if len(set(claims.values())) != 1:
        return None, "conflicting_match", claims
    return next(iter(claims.values())), next(iter(claims)), claims


def _titles(row: dict) -> set:
    return {" ".join(row[k].casefold().split()) for k in
            ("title", "original_title", "primaryTitle", "originalTitle")
            if isinstance(row.get(k), str) and row[k].strip()}


def _candidates(row: dict, index: dict, right: list) -> list:
    year = str(row.get("release_year") or row.get("release_date") or "")[:4]
    runtime = row.get("runtime_minutes", row.get("runtime"))
    positions = sorted({i for name in _titles(row) for i in index.get(name, [])})
    result = []
    for i in positions:
        candidate = right[i]
        other = candidate.get("startYear", candidate.get("start_year"))
        if year and other is not None and year != str(other):
            continue
        minutes = candidate.get("runtimeMinutes", candidate.get("runtime_minutes"))
        result.append(dict(position=i, imdb_id=candidate.get("tconst", candidate.get("imdb_id")),
                           year_equal=bool(year and year == str(other)),
                           runtime_equal=runtime is not None and str(runtime) == str(minutes)))
    return result


def match_movies(tmdb, imdb, *, find_results: dict | None = None) -> dict:
    """Match one bounded batch. Positional references preserve every input record."""
    start = perf_counter()
    stamp = datetime.now(UTC).isoformat()
    left, right = records(tmdb), records(imdb)
    claims = [evidence(row, find_results or {}) for row in left]
    ids = [row.get("tmdb_id", row.get("id")) for row in left]
    keys = [r.get("tconst", r.get("imdb_id")) for r in right]
    names = defaultdict(list)
    for i, row in enumerate(right):
        for name in _titles(row):
            names[name].append(i)
    a = pd.DataFrame({"key": [x[0] for x in claims], "left": range(len(left))}, dtype=object)
    b = pd.DataFrame({"key": [x if title_id(x) else None for x in keys],
                      "right": range(len(right))}, dtype=object)
    unique_a = a[a.key.notna() & ~a.key.duplicated(False)]
    unique_b = b[b.key.notna() & ~b.key.duplicated(False)]
    links = unique_a[unique_a.key.isin(unique_b.key)].merge(
        unique_b, on="key", validate="one_to_one").set_index("left").right.to_dict()
    # Keep the original input order, including all unmatched positions.
    aligned = a.join(pd.Series(links, name="match", dtype="Int64"), on="left", validate="one_to_one")
    links = {i: int(j) for i, j in aligned.match.dropna().items()}
    counts = Counter(x for x in ids if is_tmdb_id(x))
    owners = Counter(k for k, _, _ in claims if k)
    indexed = defaultdict(list)
    for i, key in enumerate(keys):
        if title_id(key):
            indexed[key].append(i)
    decisions, used = [], set()
    for i, (key, method, proof) in enumerate(claims):
        mid = ids[i]
        candidates, j = [], None
        status = method
        if is_tmdb_id(mid) and counts[mid] > 1:
            status = "conflicting_match"
        elif key and (owners[key] > 1 or len(indexed[key]) > 1):
            status = "ambiguous_match"
            candidates = [dict(position=p, imdb_id=key) for p in indexed[key]]
        elif i in links:
            pos = links[i]
            if right[pos].get("titleType") not in (None, "movie", "tvMovie"):
                status = "conflicting_match"
            else:
                j = pos
                used.add(j)
                status = "exact_match" if method == "imdb_id" else "verified_external_id_match"
        elif key or method == "missing_identifier":
            candidates = _candidates(left[i], names, right)
            status = ("ambiguous_match" if len(candidates) > 1 else "candidate_match"
                      if candidates else "unmatched_tmdb" if key else method)
        decisions.append(dict(position=i, imdb_position=j, tmdb_id=mid, imdb_id=key,
                              status=status, method=method, evidence=proof, candidates=candidates,
                              review=status not in TRUSTED, matched_at=stamp))
    unused = [dict(position=i, imdb_id=k, status=(
        "missing_identifier" if k is None or k == "" else "invalid_identifier" if not title_id(k)
        else "ambiguous_match" if len(indexed[k]) > 1 else "unmatched_imdb"))
        for i, k in enumerate(keys) if i not in used]
    totals = Counter(d["status"] for d in decisions + unused)
    if len(used) + len(unused) != len(right) or len(decisions) != len(left):
        raise RuntimeError("Unexpected cardinality")
    report = dict(utc=stamp, tmdb_rows=len(left), imdb_rows=len(right), matched=len(used),
                  statuses={s: totals[s] for s in STATUSES}, unused_imdb=len(unused),
                  denominator="submitted_tmdb_rows",
                  match_pct=round(100*len(used)/len(left), 4) if left else None,
                  index_bytes=sum(int(x.memory_usage(deep=True).sum()) for x in (a, b)),
                  seconds=round(perf_counter()-start, 6))
    return dict(tmdb=left, imdb=right, decisions=decisions, unused=unused, report=report)
