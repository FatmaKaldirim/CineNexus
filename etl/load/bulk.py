"""Bounded local catalogue writes with stable identities and resumable batches."""

import hashlib
import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from itertools import batched

from bson import ObjectId
from pymongo import InsertOne, UpdateOne
from pymongo.database import Database

from etl.config import Config
from etl.extract.catalogue_links import Links
from etl.extract.imdb_catalogue import FILM, PERSON, read_selection, selection
from etl.load.mongodb_indexes import check_indexes
from etl.load.mongodb_loader import _millis, _validate_documents
from etl.utils.exceptions import DataValidationError, LoadError

BATCH = 250
MOVIE_FIELDS = {"imdb_id", "title", "original_title", "release_year", "runtime_minutes",
                "ratings", "genres", "adult"}
MUTABLE = {"title", "original_title", "release_year", "runtime_minutes", "ratings",
           "genres", "name", "cast_order", "character"}


def _merge(old: dict, new: dict, observed: datetime, now: datetime) -> dict:
    """Add aliases without replacing other sources, verified labels or relationships."""
    changes = {}
    for field, value in new.items():
        if field == "sources":
            value = list(dict.fromkeys(old[field] + value))
        if field == "ratings":
            value = old.get(field, {}) | value
        if old.get(field) == value:
            continue
        if field in ("title", "name") and "wikidata" in old["sources"]:
            continue
        if field in old and field not in MUTABLE and field != "sources":
            raise LoadError("Conflicting stored identity or relationship.")
        changes[field] = value
    if changes:
        if observed <= old["fetched_at"]:
            raise LoadError("Stale or conflicting source snapshot.")
        changes.update(fetched_at=observed,
                       updated_at=max(now, old["updated_at"] + timedelta(milliseconds=1)))
    return changes


class Batch:
    """Resolve whole collections by indexed keys before the first write."""

    def __init__(self, db: Database | None, observed: datetime) -> None:
        self.db = db
        self.observed = observed
        self.now = _millis(datetime.now(UTC))
        if self.observed > self.now:
            raise LoadError("Unexpected snapshot time.")
        self.ops = {}
        self.docs = []
        self.stats = Counter()

    def stage(self, name: str, rows: list[dict], *keys: str) -> dict:
        """Resolve documents by immutable keys, including people with legacy QIDs."""
        if not rows:
            return {}
        def key(row: dict) -> tuple:
            return tuple(row[k] for k in keys)

        first = keys[0]
        query = {first: {"$in": list({r[first] for r in rows})}}
        if first == "imdb_id":
            qids = [r["wikidata_id"] for r in rows if "wikidata_id" in r]
            if qids:
                query = {"$or": [query, {"wikidata_id": {"$in": qids}}]}
        stored, aliases = {}, {}
        if self.db is not None:
            for doc in self.db[name].find(query):
                if all(k in doc for k in keys):
                    stored[key(doc)] = doc
                if first == "imdb_id" and "wikidata_id" in doc:
                    aliases[doc["wikidata_id"]] = doc
        refs = {}
        operations = []
        for data in rows:
            identity = key(data)
            if identity in refs:
                raise LoadError("Duplicate batch key.")
            old = stored.get(identity)
            alternate = aliases.get(data.get("wikidata_id"))
            if alternate:
                if old and old["_id"] != alternate["_id"]:
                    raise LoadError("Cross-source identity collision.")
                old = alternate
            if old:
                refs[identity] = old["_id"]
                if name == "movie_credits" and "wikidata" in old["sources"]:
                    data = dict(data, relationship_id=old["relationship_id"])
                if name == "movie_book_relations":
                    data = dict(data, evidence=list(dict.fromkeys(old["evidence"] + data["evidence"])))
                changes = _merge(old, data, self.observed, self.now)
                if not changes:
                    self.stats["unchanged"] += 1
                    continue
                doc = old | changes
                operations.append(UpdateOne(dict(_id=old["_id"], updated_at=old["updated_at"]),
                                            {"$set": changes}))
                self.stats["updated"] += 1
            else:
                doc = dict(data, _id=ObjectId(), created_at=self.now, updated_at=self.now,
                           fetched_at=self.observed)
                if name == "movie_book_relations":
                    doc["verified_at"] = self.now
                refs[identity] = doc["_id"]
                operations.append(InsertOne(doc))
                self.stats["inserted"] += 1
            self.docs.append((name, doc, None))
        if operations:
            self.ops[name] = operations
        return refs

    def commit(self, run_id: str, count: int) -> None:
        """A completed log is the checkpoint. Partial writes replay by source ID."""
        if self.db is None:
            return
        summary = dict(_id=ObjectId(), run_id=run_id, stage="validation", observed_at=self.now,
                       state="ready", ready=True, checked=count, clean=count, review=0, rejected=0)
        for chunk in batched(self.docs + [("etl_logs", summary, None)], 500):
            _validate_documents(self.db, chunk)
        for name, operations in self.ops.items():
            result = self.db[name].bulk_write(operations, ordered=True)
            if result.inserted_count + result.modified_count != len(operations):
                raise LoadError("Concurrent update. Repeat the batch.")
        self.db.etl_logs.update_one({"run_id": run_id}, {"$setOnInsert": summary}, upsert=True)


def project(batch: Batch, items: tuple, links: Links) -> None:
    """Build only field-allowlisted records with source-backed edges."""
    films, people, books, authors, albums = {}, {}, {}, {}, {}
    for entry in items:
        movie = entry["movie"]
        tt = movie["imdb_id"]
        if (not FILM.fullmatch(tt) or tt in films or movie["adult"] is not False
                or not movie.keys() <= MOVIE_FIELDS
                or movie["ratings"].keys() != {"imdb_rating", "imdb_vote_count"}):
            raise DataValidationError("Invalid IMDb movie.")
        films[tt] = dict(movie, sources=["imdb"])
        if tt in links.films:
            films[tt].update(wikidata_id=links.films[tt], sources=["imdb", "wikidata"])
        for credit in entry["credits"]:
            nm = credit["imdb_id"]
            if (not PERSON.fullmatch(nm) or credit["role"] not in ("cast", "director")
                    or not credit["name"].strip()):
                raise DataValidationError("Invalid IMDb credit.")
            person = dict(imdb_id=nm, name=credit["name"], sources=["imdb"])
            if nm in links.people:
                person.update(wikidata_id=links.people[nm], sources=["imdb", "wikidata"])
            if people.setdefault(nm, person) != person:
                raise DataValidationError("Conflicting person names.")
        for wid, title in links.works.get(tt, {}).items():
            books[wid] = dict(wikidata_id=wid, title=title, sources=["wikidata"])
            for aid, author in links.authors[wid].items():
                authors[aid] = dict(wikidata_id=aid, name=author, sources=["wikidata"])
        for sid, title in links.albums.get(tt, {}).items():
            albums[sid] = dict(wikidata_id=sid, title=title, sources=["wikidata"])

    movies = batch.stage("movies", list(films.values()), "imdb_id")
    persons = batch.stage("people", list(people.values()), "imdb_id")
    works = batch.stage("books", list(books.values()), "wikidata_id")
    writers = batch.stage("authors", list(authors.values()), "wikidata_id")
    music = batch.stage("soundtracks", list(albums.values()), "wikidata_id")
    credits, adaptations, scores = [], [], []
    for entry in items:
        tt = entry["movie"]["imdb_id"]
        mid = movies[tt,]
        for c in entry["credits"]:
            nm, role = c["imdb_id"], c["role"]
            fields = dict(credit_type="crew", job="Director", department="Directing")
            if role == "cast":
                fields = dict(credit_type="cast", cast_order=c["cast_order"])
                if "character" in c:
                    fields["character"] = c["character"]
            credits.append(dict(movie_id=mid, person_id=persons[nm,], role=role, **fields,
                                relationship_id=f"imdb:{tt}:{nm}:{role}", sources=["imdb"]))
        for wid in links.works.get(tt, {}):
            adaptations.append(dict(movie_id=mid, book_id=works[wid,], relation_type="based_on",
                                    verification_status="verified_adaptation",
                                    film_qid=links.films[tt], evidence=["P345", "P144", "P31"],
                                    sources=["wikidata"]))
        for sid in links.albums.get(tt, {}):
            scores.append(dict(movie_id=mid, soundtrack_id=music[sid,], relation_type="album",
                               evidence=["P406"], sources=["wikidata"]))
    pairs = [dict(book_id=works[wid,], author_id=writers[aid,], sources=["wikidata"])
             for wid in books for aid in links.authors[wid]]
    batch.stage("movie_credits", credits, "movie_id", "person_id", "role")
    batch.stage("book_authorships", pairs, "book_id", "author_id")
    batch.stage("movie_book_relations", adaptations, "movie_id", "book_id")
    batch.stage("movie_soundtrack_relations", scores, "movie_id", "relation_type", "soundtrack_id")


def run(limit: int, db: Database | None = None, *, resume: bool = False) -> dict:
    """Read five local archives plus optional WDQS files. Never initiate HTTP."""
    if type(limit) is not int or not 1 <= limit <= Config.IMDB_MAX_RESULT_LIMIT:
        raise DataValidationError("Invalid bulk limit.")
    if db is not None:
        if db.name != "cinenexus":
            raise LoadError("Unexpected target.")
        check_indexes(db)
    elif resume:
        raise LoadError("Resume requires a database.")
    links = Links()
    path, info = selection(limit, set(links.albums))
    observed = _millis(datetime.fromisoformat(info["at"]))
    stamp = json.dumps([info["signature"], links.times, BATCH], sort_keys=True)
    token = hashlib.sha256(stamp.encode()).hexdigest()[:32]
    totals = Counter()
    for index, items in enumerate(batched(read_selection(path, limit), BATCH)):
        run_id = f"bulk_{token}_{index}_{len(items)}"
        if resume and db.etl_logs.find_one({"run_id": run_id, "ready": True}, {"_id": 1}):
            totals["resumed"] += len(items)
            continue
        batch = Batch(db, observed)
        project(batch, items, links)
        batch.commit(run_id, len(items))
        totals.update(batch.stats)
        totals["processed"] += len(items)
    return dict(written=db is not None, totals=dict(totals), archive_issues=info["issues"],
                link_issues=dict(links.issues), available=info["available"])
