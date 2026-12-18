"""Project a validated graph onto the permitted Wikidata fields only."""

import re
from datetime import UTC, datetime

from bson import ObjectId
from pymongo.database import Database

from etl.load.catalogue import Sample, transform
from etl.transform.book_matching import film_items, values
from etl.utils.exceptions import DataValidationError, LoadError
from etl.utils.wikidata_identifiers import qid

MBID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")


def _one(item: dict, prop: str) -> str:
    claims = values(item, prop)
    if len(claims) != 1:
        raise DataValidationError("Missing or ambiguous Wikidata claim.")
    return claims[0]


def _label(item: dict) -> str:
    value = item.get("label")
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        raise DataValidationError("Missing or invalid Wikidata label.")
    return value.strip()


def _mbid(item: dict, prop: str) -> str:
    value = _one(item, prop)
    if not MBID.fullmatch(value):
        raise DataValidationError("Invalid external music identity.")
    return value


class Plan:
    """Resolve aliases and references before the first write, including on replay."""

    def __init__(self, db: Database | None, observed: datetime) -> None:
        self.db = db
        self.observed = observed.astimezone(UTC)
        self.rows = {}
        self.aliases = {}

    def add(self, name: str, key: dict, fields: dict, aliases: tuple = ()) -> ObjectId:
        """An additional identity must never point to another document."""
        identity = (name, tuple(sorted(key.items())))
        doc = dict(key, **fields, sources=["wikidata"])
        if identity in self.rows:
            existing, _, _ = self.rows[identity]
            if existing != dict(doc, _id=existing["_id"]):
                raise LoadError("Conflicting data in one batch.")
            return existing["_id"]
        candidates = [key] + [{alias: fields[alias]} for alias in aliases]
        for part in candidates:
            token = (name, tuple(sorted(part.items())))
            if self.aliases.setdefault(token, identity) != identity:
                raise LoadError("Conflicting batch identity.")
        previous = None
        if self.db is not None:
            matches = list(self.db[name].find({"$or": candidates}).limit(2))
            if len(matches) > 1:
                raise LoadError("Multiple stored identities.")
            if matches:
                previous = matches[0]
                if (not previous.get("sources") or "wikidata" not in previous["sources"]
                        or not set(previous["sources"]) <= {"imdb", "wikidata"}
                        or any(previous.get(k) != v for k, v in key.items())
                        or any(k in previous and previous[k] != fields[k] for k in aliases)):
                    raise LoadError("Stored identity or provenance conflict.")
                doc["sources"] = previous["sources"]
        oid = previous["_id"] if previous else ObjectId()
        doc["_id"] = oid
        self.rows[identity] = doc, previous, key
        return oid


def _direction(plan: Plan, graph: dict, entities: dict, key: str, mid: int,
               movie: ObjectId) -> None:
    verified = {e["tmdb_person_id"] for e in graph["relationships"]
                if e["tmdb_movie_id"] == mid and e["role"] == "director"}
    directors = values(entities[key], "P57")
    matched = set()
    for director in directors:
        person = entities[qid(director)]
        raw = _one(person, "P4985")
        if not re.fullmatch("[1-9][0-9]{0,17}", raw) or int(raw) not in verified:
            raise DataValidationError("Unconfirmed director identity.")
        matched.add(int(raw))
        ref = plan.add("people", dict(wikidata_id=director),
                       dict(name=_label(person), tmdb_id=int(raw)), ("tmdb_id",))
        plan.add("movie_credits", dict(relationship_id=f"wd:{key}:P57:{director}"),
                 dict(movie_id=movie, person_id=ref, role="director", job="Director",
                      department="Directing", credit_type="crew"))
    if not verified or matched != verified:
        raise DataValidationError("Incomplete direction evidence.")


def _books(plan: Plan, graph: dict, entities: dict, films: dict) -> None:
    works = {}
    for link in graph["adaptations"]:
        wid = qid(link["work_id"])
        if link["review"]:
            raise DataValidationError("Work needs review.")
        details = graph["works"][wid]
        fields = dict(title=_label(entities[wid]), kind=details["kind"])
        if details.get("first_year"):
            fields["first_publish_year"] = details["first_year"]
        work = plan.add("books", dict(wikidata_id=wid), fields)
        works[wid] = work
        plan.add("movie_book_relations", dict(movie_id=films[link["tmdb_id"]], book_id=work),
                 dict(film_qid=link["film_qid"], relation_type="based_on",
                      verification_status="verified_adaptation", evidence=link["evidence"]))
    for wid, aid in graph["authorships"]:
        author = plan.add("authors", dict(wikidata_id=qid(aid)), dict(name=_label(entities[aid])))
        plan.add("book_authorships", dict(author_id=author, book_id=works[wid]), {})


def _music(plan: Plan, graph: dict, entities: dict, films: dict) -> None:
    for edge in graph["soundtracks"]:
        album = qid(edge["album"])
        row = entities[album]
        payload = dict(title=_label(row))
        if values(row, "P436"):
            payload["musicbrainz_release_group_id"] = _mbid(row, "P436")
        group_key = "musicbrainz_release_group_id"
        aliases = (group_key,) if group_key in payload else ()
        target = plan.add("soundtracks", dict(wikidata_id=album), payload, aliases)
        plan.add("movie_soundtrack_relations",
                 dict(movie_id=films[edge["movie"]], relation_type="album", soundtrack_id=target),
                 dict(evidence=["P406"]))
    for edge in graph["composers"]:
        composer = qid(edge["composer"])
        item = entities[composer]
        if "P86" not in edge["evidence"]:
            raise DataValidationError("No independent composer evidence.")
        if values(item, "P434"):
            ref = plan.add("artists", dict(wikidata_id=composer),
                           dict(name=_label(item), musicbrainz_artist_id=_mbid(item, "P434")),
                           ("musicbrainz_artist_id",))
            target = dict(artist_id=ref)
        else:
            target = dict(composer_qid=composer)
        plan.add("movie_soundtrack_relations",
                 dict(movie_id=films[edge["movie"]], relation_type="composer", **target),
                 dict(evidence=["P86"]))


def prepare(sample: Sample, db: Database | None = None) -> tuple[Plan, dict]:
    """Project into a fresh plan. Only independently identified entities are eligible."""
    batch = transform(sample)
    entities = sample.entities
    plan = Plan(db, sample.observed_at)
    films = {}
    for movie in batch["movies"]:
        keys, _ = film_items(movie, entities)
        if len(keys) != 1:
            raise DataValidationError("Ambiguous Wikidata film.")
        key = keys[0]
        item = entities[key]
        mid = movie["tmdb_id"]
        if _one(item, "P4947") != str(mid) or _one(item, "P345") != movie["imdb_id"]:
            raise DataValidationError("Missing independent movie evidence.")
        films[mid] = plan.add("movies", dict(wikidata_id=key),
                              dict(title=_label(item), tmdb_id=int(_one(item, "P4947")),
                                   imdb_id=_one(item, "P345")), ("tmdb_id", "imdb_id"))
        _direction(plan, batch["people"], entities, key, mid, films[mid])
    _books(plan, batch["books"], entities, films)
    _music(plan, batch["music"], entities, films)
    return plan, batch["validation"]
