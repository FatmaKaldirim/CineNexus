"""Evidence-based adaptations, separate from bibliographic enrichment."""

import re
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import UTC, datetime
from time import perf_counter

import pandas as pd

from etl.clients.tmdb_client import is_tmdb_id
from etl.extract.google_books_extractor import safe_link
from etl.transform.matching import records, title_id
from etl.transform.normalization import language
from etl.utils.exceptions import DataValidationError
from etl.utils.google_books_identifiers import canonical_isbn, identifiers, volume_id
from etl.utils.open_library_identifiers import normalize_olid
from etl.utils.wikidata_identifiers import from_uri, qid

TYPES = {"Q8261": "novel", "Q49084": "short_story", "Q149537": "novella",
         "Q25379": "play", "Q1004": "comic", "Q1760610": "comic_book",
         "Q5185279": "poem", "Q7725634": "literary_work"}
OTHER = {"Q11424", "Q5398426", "Q482994", "Q1190554"}


def valid(func, *args):
    """Keep malformed source values out of identity indexes."""
    try:
        return func(*args)
    except (DataValidationError, ValueError, TypeError):
        return None


def values(item, prop):
    """Read either extractor bindings or compact claim lists."""
    raw = item.get("data", item).get("claims", {}).get(prop, [])
    result = []
    for term in raw if isinstance(raw, list) else [raw]:
        value = term.get("value") if isinstance(term, dict) else term
        if isinstance(value, str) and value.startswith("http://www.wikidata.org/entity/"):
            value = valid(from_uri, value)
        if isinstance(value, str) and value and value not in result:
            result.append(value)
    return result


def label(item):
    data = item.get("data", item)
    return data.get("labels", {}).get("en") or data.get("label") or data.get("title")


def film_items(movie, entities):
    """Reject a conflicting second source ID, duplicate entities or incomplete evidence."""
    mid, imdb = movie.get("tmdb_id"), movie.get("imdb_id")
    if not is_tmdb_id(mid) or imdb is not None and not title_id(imdb):
        return [], "conflicting_match"
    found = []
    for key, item in entities.items():
        a, b = values(item, "P345"), values(item, "P4947")
        if imdb not in a and str(mid) not in b:
            continue
        if ((imdb and a and a != [imdb]) or b and b != [str(mid)]
                or len(a) > 1 or not valid(qid, key)):
            return [], "conflicting_match"
        if "Q11424" in values(item, "P31") and not item.get("truncated"):
            found.append(key)
    return found, "ambiguous_match" if len(found) > 1 else "unmatched" if not found else "identified"


def _norm(text):
    return " ".join(text.casefold().split()) if isinstance(text, str) else ""


def _links(item, field, entity):
    result = []
    for row in item.get(field) or []:
        if isinstance(row, dict):
            row = row.get("author", row)
        key = valid(normalize_olid, row.get("key") if isinstance(row, dict) else row, entity)
        if key and key not in result:
            result.append(key)
    return result


def _year(value):
    match = re.match(r"^\+?(\d{4})(?:-|$)", str(value))
    return int(match[1]) if match else None


def _editions(editions, volumes, works, review):
    """ISBN equivalence identifies an edition, never its film or underlying work."""
    result, index = {}, defaultdict(set)
    for row in editions:
        eid = valid(normalize_olid, row.get("key"), "edition")
        if not eid or eid in result:
            review.append(("conflicting_match", "edition", row))
            continue
        codes = {c for field in ("isbn_10", "isbn_13") for raw in row.get(field) or []
                 if (c := valid(canonical_isbn, raw))}
        parents = _links(row, "works", "work")
        parent = "ol:"+parents[0] if len(parents) == 1 else None
        refs = [key for key, w in works.items() if parent and w.get("ol_id") == parents[0]]
        langs = [valid(language, x.get("key") if isinstance(x, dict) else x)
                 for x in row.get("languages", [])]
        result[eid] = dict(edition_id=eid, work_id=refs[0] if len(refs) == 1 else parent,
                           ol_work_ids=parents, title=row.get("title"), date=row.get("publish_date"),
                           authors=_links(row, "authors", "author"), languages=langs, isbn13=sorted(codes),
                           url="https://openlibrary.org/books/"+eid, volumes=[], source=row)
        if len(parents) > 1 or len(refs) > 1 or len(codes) > 1:
            review.append(("ambiguous_match", eid, row))
        if len(codes) == 1:
            index[next(iter(codes))].add(eid)
    seen = set()
    for volume in volumes:
        vid = valid(volume_id, volume.get("id"))
        if not vid or vid in seen:
            review.append(("conflicting_match", "volume", volume))
            continue
        seen.add(vid)
        info = volume.get("volumeInfo") or {}
        ids, issues = identifiers(info)
        codes = {canonical_isbn(x) for x in ids}
        hits = {eid for code in codes for eid in index[code]}
        if len(hits) != 1 or len(codes) > 1 or "invalid_isbn" in issues:
            choices = [k for k, e in result.items() if _norm(e["title"]) and
                       _norm(e["title"]) == _norm(info.get("title"))]
            status = ("conflicting_match" if len(codes) > 1 or "invalid_isbn" in issues else
                      "ambiguous_match" if len(hits) > 1 or len(choices) > 1 else
                      "candidate_match" if choices else "unmatched")
            review.append((status, sorted(hits) or choices, volume))
            continue
        edition = result[next(iter(hits))]
        problems = []
        if edition["languages"] and info.get("language") and info["language"] not in edition["languages"]:
            problems.append("language")
        if _year(edition["date"]) and _year(info.get("publishedDate")) not in (None, _year(edition["date"])):
            problems.append("date")
        if info.get("title") and edition["title"] and _norm(info["title"]) != _norm(edition["title"]):
            problems.append("title")
        if problems:
            review.append(("conflicting_match", problems, volume))
        edition["volumes"].append(dict(volume_id=vid, status="verified_edition_match",
                                      method="isbn", conflicts=problems, source=volume,
                                      links={k: info[k] for k in ("infoLink", "previewLink")
                                             if safe_link(info.get(k))}))
    return result


def match_books(movies, entities, *, ol_works=(), editions=(), authors=(), volumes=(), people=()):
    """Build both directions of film/work and work/author links without merging by name."""
    start = perf_counter()
    stamp = datetime.now(UTC).isoformat()
    works, writers, links, review, film_status = {}, {}, {}, [], {}
    by_ol, author_links = {}, set()
    for author in authors:
        aid = valid(normalize_olid, author.get("key"), "author")
        if aid:
            writers["ol:"+aid] = dict(name=author.get("name"), ol_id=aid, source=author)
    for row in ol_works:
        oid = valid(normalize_olid, row.get("key"), "work")
        if oid and oid not in by_ol:
            by_ol[oid] = row
        else:
            review.append(("conflicting_match", "work", row))
    films = records(movies)
    for movie in films:
        mid = movie.get("tmdb_id")
        matches, status = film_items(movie, entities)
        if len(matches) != 1:
            review.append((status, mid, matches))
            film_status[mid] = status
            continue
        fq = matches[0]
        targets = values(entities[fq], "P144")
        film_status[mid] = "source_found" if targets else "unmatched"
        if not targets:
            review.append(("unmatched", mid, fq))
        for wid in targets:
            item = entities.get(wid, {})
            classes = set(values(item, "P31"))
            kinds = [TYPES[k] for k in TYPES if k in classes]
            if not valid(qid, wid) or item.get("truncated") or not kinds or classes & OTHER:
                reason = ("conflicting_match" if kinds and classes & OTHER else
                          "non_literary_source" if classes & OTHER else "insufficient_evidence")
                review.append((reason, mid, wid))
                continue
            if wid not in works:
                years = sorted({y for raw in values(item, "P577") if (y := _year(raw))})
                ids = [x for x in values(item, "P648") if valid(normalize_olid, x, "work")]
                work = works[wid] = dict(work_id=wid, title=label(item), kind=kinds[0],
                    first_year=years[0] if len(years) == 1 else None, precision="year" if len(years)==1 else None,
                    ol_ids=ids, ol_id=None, source=item, conflicts=[], fetched_at=item.get("fetched_at"))
                if len(years) > 1:
                    work["conflicts"].append("publication_year")
                for aid in values(item, "P50"):
                    if valid(qid, aid):
                        writer = entities.get(aid, {})
                        writers[aid] = dict(qid=aid, name=label(writer), source=writer)
                        author_links.add((wid, aid))
                if len(ids) > 1:
                    review.append(("ambiguous_match", wid, ids))
                for oid, row in by_ol.items():
                    direct = oid in ids
                    names = [work["title"], *(item.get("alternate_titles") or [])]
                    if not direct and not any(_norm(t) and _norm(t) == _norm(row.get("title")) for t in names):
                        continue
                    problems = []
                    if work["title"] and row.get("title") and _norm(work["title"]) != _norm(row["title"]):
                        problems.append("title")
                    year = _year(row.get("first_publish_year") or row.get("first_publish_date"))
                    if year and work["first_year"] and year != work["first_year"]:
                        problems.append("year")
                    if row.get("kind") and row["kind"] != work["kind"]:
                        problems.append("type")
                    names_a = {_norm(writers[a]["name"]) for w, a in author_links if w == wid}
                    names_b = {_norm(writers.get("ol:"+a, {}).get("name")) for a in _links(row,"authors","author")}
                    if names_a - {""} and names_b - {""} and not (names_a & names_b - {""}):
                        problems.append("author")
                    if ids and not direct:
                        problems.append("ol_id")
                    if problems:
                        work["conflicts"].extend(problems)
                        review.append(("conflicting_match", wid, (oid, problems)))
                    elif direct and len(ids) == 1:
                        work.update(ol_id=oid, open_library=row, status="verified_work_match")
                    elif not direct:
                        review.append(("candidate_match", wid, oid))
            work = works[wid]
            links[(mid, wid)] = dict(movie_id=movie.get("movie_id") or f"film:tmdb:{mid}",
                tmdb_id=mid, imdb_id=movie.get("imdb_id"), film_qid=fq, work_id=wid,
                ol_id=work["ol_id"], relationship="based_on", method="wikidata",
                evidence=["P345" if movie.get("imdb_id") in values(entities[fq],"P345") else "P4947",
                          "P144", "P31"], status="verified_adaptation", verified_at=stamp,
                urls=["https://www.wikidata.org/wiki/"+x for x in (fq, wid)],
                conflicts=work["conflicts"], review=bool(work["conflicts"] or len(work["ol_ids"])>1))
    for oid, row in by_ol.items():
        key = next((k for k,v in works.items() if v["ol_id"] == oid), "ol:"+oid)
        works.setdefault(key, dict(work_id=key, title=row.get("title"), ol_id=oid, source=row,
                                   first_year=_year(row.get("first_publish_year") or row.get("first_publish_date"))))
        for aid in _links(row, "authors", "author"):
            writers.setdefault("ol:"+aid, dict(name=None, ol_id=aid))
            author_links.add((key, "ol:"+aid))
    for person in people:
        key = (person.get("external_ids") or {}).get("wikidata_id")
        if key in writers and valid(qid,key):
            writers[key]["person_id"] = person.get("person_id")
    books = _editions(editions, volumes, works, review)
    adapted = {k for k,_ in links}
    report = dict(utc=stamp, films=len(films), source_films=sum(x=="source_found" for x in film_status.values()),
                  adaptations=len(links), adapted_films=len(adapted), works=len(works), authors=len(writers),
                  editions=len(books), ol_matches=sum(w.get("status")=="verified_work_match" for w in works.values()),
                  google_matches=sum(len(b["volumes"]) for b in books.values()),
                  review=dict(Counter(r[0] for r in review)), verified_pct=100*len(adapted)/len(films) if films else None,
                  link_bytes=int(pd.DataFrame(links.values()).memory_usage(deep=True).sum()),
                  seconds=round(perf_counter()-start,6))
    return deepcopy(dict(works=works, authors=writers, authorships=sorted(author_links), editions=books,
                         adaptations=list(links.values()), review=review, report=report))


def query(graph, *, movie=None, work=None, author=None, adapted_only=False, section="adaptations"):
    """Filter verified edges, works, editions or review candidates."""
    ids = set(graph["works"])
    if author:
        ids &= {w for w,a in graph["authorships"] if a == author}
    if work:
        ids &= {work}
    if adapted_only or movie is not None:
        ids &= {e["work_id"] for e in graph["adaptations"] if movie is None or e["tmdb_id"] == movie}
    if section == "works":
        return [graph["works"][k] for k in sorted(ids)]
    if section == "editions":
        return [b for b in graph["editions"].values() if b["work_id"] in ids]
    if section == "review":
        return graph["review"]
    return [e for e in graph["adaptations"] if e["work_id"] in ids and
            (movie is None or e["tmdb_id"] == movie)]
