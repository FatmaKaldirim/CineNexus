"""Acquire and check a bounded sample. Source responses never go to disk."""

from dataclasses import dataclass
from datetime import UTC, datetime

from etl.clients.tmdb_client import TMDbClient
from etl.clients.wikidata_client import WikidataClient
from etl.config import Config
from etl.extract.imdb_extractor import IMDbExtractor
from etl.transform.book_matching import match_books, values
from etl.transform.book_matching_runner import SAMPLE, load_items
from etl.transform.matching import title_id
from etl.transform.merging import merge_movies
from etl.transform.provider_matching import match_providers
from etl.transform.relationships import build_relationships
from etl.transform.soundtrack_matching import match_soundtracks
from etl.transform.validation import validate
from etl.utils.exceptions import DataValidationError
from etl.utils.retry import RetryPolicy
from etl.utils.wikidata_identifiers import from_uri, qid

# Optional live hints only. The archive loader does not use this list.
FILMS = tuple(dict.fromkeys((438631, 120, 238, *SAMPLE)))


@dataclass(repr=False)
class Sample:
    """Transient source data. No caller-provided readiness flag is accepted."""

    films: list[dict]
    imdb: list[dict]
    entities: dict
    observed_at: datetime


def _targets(items: list[dict], *props: str) -> list[str]:
    return sorted({qid(v) for row in items for prop in props for v in values(row, prop)})


def _entities(client: WikidataClient, films: list[str]) -> dict:
    entities = {}
    load_items(client, films, entities, ("P31", "P345", "P4947", "P144", "P57", "P86", "P406"))
    related = _targets(list(entities.values()), "P144", "P57", "P86", "P406")
    if not related or len(related) > max(32, 12 * len(films)):
        raise DataValidationError("Missing or excessive related entities.")
    load_items(client, related, entities, ("P31", "P50", "P4985", "P434", "P436"))
    works = _targets([entities[film] for film in films], "P144")
    if works:
        load_items(client, works, entities, ("P577",))
    authors = _targets(list(entities.values()), "P50")
    load_items(client, sorted(set(related + authors)), entities)
    film_labels(client.get_labels(films, "tr,en"), films, entities)
    return entities


def film_labels(page: dict, films: list[str], entities: dict) -> None:
    """Prefer Turkish labels, with English as a fallback. Never copy TMDb titles."""
    if page["truncated"]:
        raise DataValidationError("Incomplete film labels.")
    for row in page["rows"]:
        key = from_uri(row["item"]["value"])
        lang = row["label"].get("xml:lang")
        if key not in films or lang not in ("tr", "en"):
            raise DataValidationError("Unexpected film label.")
        if lang == "tr" or not entities[key].get("label"):
            entities[key]["label"] = row["label"]["value"]


def acquire(limit: int, attempts: dict[str, int], *,
            hints: dict[int, str] | None = None) -> Sample:
    """Query TMDb and WDQS sequentially with hard caps. Read local IMDb once."""
    maximum = len(FILMS) if hints is None else Config.IMDB_MAX_LOOKUP_IDS
    if type(limit) is not int or not 1 <= limit <= maximum:
        raise DataValidationError("Invalid live selection size.")
    if hints is None:
        hints = {mid: SAMPLE[mid] for mid in FILMS[:limit]}
    if (len(hints) != limit or any(type(k) is not int or not 0 < k < 10**15 for k in hints)
            or len({qid(v) for v in hints.values()}) != limit):
        raise DataValidationError("Expected unique film and Wikidata identities.")
    selected = list(hints)
    retry = RetryPolicy(max_retries=0)
    films = []
    with TMDbClient(max_http_attempts=2 * limit, retry_policy=retry) as tmdb:
        try:
            for mid in selected:
                row = tmdb.get_movie_details(mid, append_to_response=("credits",))
                if row.get("id") != mid or not title_id(row.get("imdb_id")):
                    raise DataValidationError("Unexpected TMDb movie identity.")
                region = tmdb.get_movie_watch_providers(mid)
                if region.get("id") != mid:
                    raise DataValidationError("Unexpected availability identity.")
                films.append(dict(row, watch_providers=region))
        finally:
            attempts["tmdb"] = tmdb.http_attempts
    cap = min(Config.WIKIDATA_MAX_HTTP_ATTEMPTS_PER_RUN, max(9, 3 * limit))
    with WikidataClient(max_http_attempts=cap, retry_policy=retry) as wd:
        try:
            entities = _entities(wd, list(hints.values()))
            for mid, key in hints.items():
                if values(entities.get(key, {}), "P4947") != [str(mid)]:
                    raise DataValidationError("Film hint was not confirmed.")
        finally:
            attempts["wikidata"] = wd.stats["http_attempts"]
    observed = datetime.now(UTC)
    local = IMDbExtractor().get_movies_by_imdb_ids([row["imdb_id"] for row in films])
    if local["missing_ids"]:
        raise DataValidationError("Incomplete local film lookup.")
    return Sample(films, local["records"], entities, observed)


def _credits(row: dict) -> dict:
    credits = row.get("credits") or {}
    if credits.get("id", row["id"]) != row["id"]:
        raise DataValidationError("Inconsistent credit identity.")
    crew = [r for r in credits.get("crew", []) if r.get("job") == "Director"]
    if not crew:
        raise DataValidationError("No verified director.")
    return dict(id=row["id"], cast=credits.get("cast", []), crew=crew)


def _region(row: dict) -> dict:
    payload = row["watch_providers"]
    results = payload["results"]
    return {"id": payload["id"], "results": {"TR": results["TR"]} if "TR" in results else {}}


def transform(sample: Sample) -> dict:
    """Validate only the selected fields: film identity, direction, work, score and TR."""
    if sample.observed_at.utcoffset() is None:
        raise DataValidationError("Source time requires a UTC offset.")
    keys = [dict(id=row["id"], title=row["title"], imdb_id=row["imdb_id"])
            for row in sample.films]
    identity = [dict(tconst=row["tconst"], titleType=row["titleType"]) for row in sample.imdb]
    catalogue = merge_movies(keys, identity)
    movies = catalogue["movies"]
    if (not movies or len(movies) != len(keys) or len(identity) != len(keys)
            or catalogue["report"]["matched"] != len(keys)):
        raise DataValidationError("Incomplete film identity match.")
    rows = {r["id"]: r for r in sample.films}
    credits = [dict(m, credits=_credits(rows[m["tmdb_id"]])) for m in movies]
    regional = [dict(m, watch_providers=_region(rows[m["tmdb_id"]]),
                     fetched_at=sample.observed_at.isoformat()) for m in movies]
    people = build_relationships(credits)
    graphs = dict(movies=movies, people=people, books=match_books(movies, sample.entities),
                  music=match_soundtracks(people, sample.entities),
                  platforms=match_providers(regional, regions=["TR"]))
    # Missing claims are allowed. Invalid identifiers are not empty edges.
    for entity in sample.entities.values():
        for target in values(entity, "P406"):
            if qid(target) not in sample.entities:
                raise DataValidationError("Missing soundtrack entity.")
    checked = validate(**graphs)
    if not checked["report"]["ready"]:
        raise DataValidationError("Validation refused batch: " + checked["report"]["state"])
    expected = set(rows)
    for section, edges, field in (
        ("people", "relationships", "tmdb_movie_id"), ("platforms", "observations", "tmdb_id"),
    ):
        if {r[field] for r in graphs[section][edges]} != expected:
            raise DataValidationError("Incomplete relationship coverage.")
    return dict(graphs, validation=checked["report"])
