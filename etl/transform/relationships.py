"""Build a source-local film/person graph from movie credits, without network I/O."""

import hashlib
import json
import re
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import UTC, datetime
from itertools import islice
from time import perf_counter

import pandas as pd

from etl.clients.tmdb_client import is_tmdb_id
from etl.transform.matching import records

PROFILE = ("name original_name also_known_as birthday deathday place_of_birth biography "
           "profile_path known_for_department popularity homepage external_ids imdb_id "
           "gender fetched_at").split()


def _person(pid: int, row: dict, people: dict, conflicts: dict) -> None:
    """Prefer supplied details, fill gaps from credits and retain competing facts."""
    person = people.setdefault(pid, dict(person_id=f"person:tmdb:{pid}", tmdb_id=pid,
                                         source="tmdb", **dict.fromkeys(PROFILE)))
    ext = row.get("external_ids")
    for field in PROFILE:
        value = row.get(field)
        if field == "imdb_id" and isinstance(ext, dict):
            other = ext.get("imdb_id")
            if value and other and other != value:
                conflicts[pid].append((field, value, other))
            value = value or other
        if value is None or value == "":
            continue
        if field == "imdb_id" and not re.fullmatch(r"nm[0-9]{7,}", str(value)):
            conflicts[pid].append((field, None, value))
            continue
        if person[field] is None:
            person[field] = deepcopy(value)
        elif person[field] != value and field != "fetched_at":
            item = (field, person[field], value)
            if item not in conflicts[pid]:
                conflicts[pid].append(item)


def _relation(mid, pid, section, credit, collected):
    """Use exact source jobs. Never infer directing from a person's usual department."""
    cid = credit.get("credit_id")
    if cid == "":
        cid = None
    if cid is not None and (not isinstance(cid, str) or not re.fullmatch("[a-zA-Z0-9_-]{1,128}", cid)):
        raise ValueError("invalid_credit_id")
    job, dept, character, order = (credit.get(k) for k in ("job", "department", "character", "order"))
    if section == "cast":
        if character is not None and not isinstance(character, str):
            raise ValueError("invalid_character")
        if order is not None and (type(order) is not int or order < 0):
            raise ValueError("invalid_order")
        kind = "cast"
        job = dept = None
    else:
        if not isinstance(job, str) or not job.strip() or not isinstance(dept, str) or not dept.strip():
            raise ValueError("invalid_job")
        character = order = None
        kind = "director" if job == "Director" and dept == "Directing" else "crew"
    signature = (mid, pid, section, character, job, dept)
    fallback = json.dumps(signature, ensure_ascii=False).encode()
    rid = "credit:"+cid if cid else "derived:"+hashlib.sha256(fallback).hexdigest()
    return dict(relationship_id=rid, movie_id=f"film:tmdb:{mid}", person_id=f"person:tmdb:{pid}",
                tmdb_movie_id=mid, tmdb_person_id=pid, credit_id=cid, credit_type=section,
                role=kind, character=character, cast_order=order, job=job, department=dept,
                source="tmdb", fetched_at=credit.get("fetched_at", collected), status="valid")


def _compare(films, people, edges, filmographies):
    """Compare person-side references to known credits, without inventing catalogue films."""
    outside, differences, invalid = [], [], []
    for pid, data in filmographies.items():
        if not is_tmdb_id(pid) or not isinstance(data, dict) or data.get("id", pid) != pid:
            invalid.append("invalid_person")
            continue
        actual = {(e["tmdb_movie_id"], e["credit_type"], e["job"], e["character"])
                  for e in edges if e["tmdb_person_id"] == pid}
        expected = set()
        for section in ("cast", "crew"):
            credits = data.get(section)
            if not isinstance(credits, list):
                invalid.append("missing_section")
                continue
            for row in credits:
                mid = row.get("id") if isinstance(row, dict) else None
                if not is_tmdb_id(mid):
                    invalid.append("invalid_movie")
                    continue
                if mid not in films:
                    outside.append(dict(tmdb_movie_id=mid, tmdb_person_id=pid, credit_type=section,
                                        status="external_movie", credit=deepcopy(row)))
                    continue
                job = row.get("job") if section == "crew" else None
                char = row.get("character") if section == "cast" else None
                if any(v is not None and not isinstance(v, str) for v in (job, char)):
                    invalid.append("invalid_role")
                    continue
                expected.add((mid, section, job, char))
        for signature in sorted(actual ^ expected, key=str):
            differences.append(dict(person=pid, signature=signature,
                                    side="movie" if signature in actual else "person"))
        if pid not in people:
            invalid.append("missing_person")
    return outside, differences, invalid


def build_relationships(movies, *, details=(), filmographies=None, chunk_size: int = 100) -> dict:
    """Stream film batches. Only unique profiles, catalogue projections and edges accumulate."""
    if type(chunk_size) is not int or not 1 <= chunk_size <= 1000:
        raise ValueError("Invalid chunk size")
    start = perf_counter()
    people, films, edges, blocked = {}, {}, {}, set()
    conflicts, review, counts = defaultdict(list), [], Counter()
    for row in records(details):
        counts["details_seen"] += 1
        pid = row.get("id", row.get("tmdb_id"))
        if is_tmdb_id(pid):
            _person(pid, row, people, conflicts)
        else:
            counts["invalid_details"] += 1
    stream = iter(records(movies) if isinstance(movies, (pd.DataFrame, dict)) else movies)
    peak = 0
    while batch := list(islice(stream, chunk_size)):
        groups = []
        for movie in batch:
            counts["films_seen"] += 1
            mid = movie.get("tmdb_id", movie.get("id"))
            if (not is_tmdb_id(mid) or movie.get("id", mid) != mid
                    or movie.get("movie_id", f"film:tmdb:{mid}") != f"film:tmdb:{mid}"):
                counts["missing_movie"] += 1
                review.append(("missing_movie", movie))
                continue
            if mid in films:
                counts["duplicate_movie"] += 1
                review.append(("duplicate_movie", movie))
                continue
            films[mid] = dict(movie_id=f"film:tmdb:{mid}", tmdb_id=mid,
                              **{k: movie.get(k) for k in ("title", "release_date", "release_year",
                                                           "genres", "imdb_id", "imdb_rating")})
            credits = movie.get("credits")
            if not isinstance(credits, dict) or credits.get("id", mid) != mid:
                counts["invalid_credits"] += 1
                review.append(("invalid_credits", movie))
                continue
            for section in ("cast", "crew"):
                items = credits.get(section)
                if not isinstance(items, list):
                    counts["missing_sections"] += 1
                    continue
                if items:
                    groups.append(dict(mid=mid, section=section, item=items,
                                       collected=movie.get("fetched_at", credits.get("fetched_at"))))
        if not groups:
            continue
        frame = pd.DataFrame(groups, dtype=object).explode("item", ignore_index=True)
        peak = max(peak, int(frame.memory_usage(deep=True).sum()))
        for mid, section, item, collected in frame.itertuples(index=False, name=None):
            counts["credits_seen"] += 1
            pid = item.get("id") if isinstance(item, dict) else None
            try:
                if not is_tmdb_id(pid):
                    raise ValueError("missing_person")
                if item.get("movie_id", mid) != mid:
                    raise ValueError("orphan_movie")
                edge = _relation(mid, pid, section, item, collected)
            except ValueError as exc:
                counts["invalid"] += 1
                counts[str(exc)] += 1
                review.append((str(exc), mid, item))
                continue
            counts["valid_people_seen"] += 1
            _person(pid, {"fetched_at": collected, **item}, people, conflicts)
            rid = edge["relationship_id"]
            if edge["credit_id"] is None:
                counts["missing_credit_id"] += 1
            if rid in blocked:
                counts["conflicting"] += 1
                review.append(("conflict", edge))
            elif rid in edges:
                previous = edges[rid]
                if previous | {"fetched_at": edge["fetched_at"]} == edge:
                    counts["duplicates"] += 1
                else:
                    blocked.add(rid)
                    counts["conflicting"] += 2
                    review.extend([("conflict", edges.pop(rid)), ("conflict", edge)])
            else:
                edges[rid] = edge
    owners = defaultdict(list)
    for pid, person in people.items():
        person["status"] = "profile" if person["name"] else "reference_only"
        if person["imdb_id"]:
            owners[person["imdb_id"]].append(pid)
    for pids in owners.values():
        if len(pids) > 1:
            for pid in pids:
                conflicts[pid].append(("shared_imdb_id", tuple(pids)))
    links = list(edges.values())
    multi = 0
    if links:
        table = pd.json_normalize(links)
        for key, values in (("tmdb_movie_id", films), ("tmdb_person_id", people)):
            table = table.merge(pd.DataFrame({key: list(values)}), how="left", on=key,
                                validate="many_to_one", indicator=True)
            if not table.pop("_merge").eq("both").all():
                raise RuntimeError("Orphan link")
        table["task"] = table.job.fillna("cast")
        multi = int((table.groupby("tmdb_person_id").task.nunique() > 1).sum())
    outside, differences, invalid = _compare(films, people, links, filmographies or {})
    roles = Counter(e["role"] for e in links)
    if counts["credits_seen"] != len(links)+sum(counts[k] for k in ("duplicates", "conflicting", "invalid")):
        raise RuntimeError("Credit accounting mismatch")
    report = {k: counts[k] for k in ("films_seen", "credits_seen", "missing_movie", "missing_person",
              "duplicate_movie", "invalid", "duplicates", "conflicting", "missing_credit_id",
              "orphan_movie", "invalid_credits", "missing_sections", "invalid_details")}
    report.update(utc=datetime.now(UTC).isoformat(), films=len(films), people=len(people),
                  people_seen=counts["valid_people_seen"]+counts["details_seen"],
                  relationships=len(links), cast=roles["cast"], director=roles["director"],
                  crew=roles["crew"], multi_role=multi, conflicting_people=len(conflicts),
                  external_references=len(outside), filmography_differences=len(differences),
                  invalid_references=len(invalid), max_chunk_bytes=peak,
                  seconds=round(perf_counter()-start, 6))
    return dict(films=films, people=people, relationships=links, conflicts=dict(conflicts),
                review=review, external=outside, differences=differences, invalid_references=invalid,
                report=report)


def query(graph: dict, *, movie_id=None, person_id=None, role=None, job=None, year=None) -> list:
    """Filter by numeric TMDb IDs. Sort filmographies newest first, cast by source order."""
    result = []
    for edge in graph["relationships"]:
        mid = edge["tmdb_movie_id"]
        film = graph["films"][mid]
        if movie_id is not None and movie_id != mid:
            continue
        if person_id is not None and person_id != edge["tmdb_person_id"]:
            continue
        if role and role != edge["role"] or job and job != edge["job"]:
            continue
        if year is not None and str(year) != str(film.get("release_year") or film.get("release_date"))[:4]:
            continue
        result.append(dict(edge, film=film))
    result.sort(key=lambda e: (e["cast_order"] is None, e["cast_order"]))
    if person_id is not None:
        result.sort(key=lambda e: str(e["film"]["release_date"] or e["film"]["release_year"] or ""),
                    reverse=True)
    return result
