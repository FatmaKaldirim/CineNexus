"""Build detached MongoDB document validators. No connection or installation."""

from copy import deepcopy

Schema = dict[str, object]

REFERENCES = {
    "movie_id": "movies",
    "person_id": "people",
    "author_id": "authors",
    "book_id": "books",
    "soundtrack_id": "soundtracks",
    "release_id": "soundtrack_releases",
    "recording_id": "recordings",
    "artist_id": "artists",
    "artist_ids": "artists",
    "observation_id": "availability_observations",
    "watch_provider_id": "watch_providers",
}


def _text(pattern: str = r"\S", limit: int = 512) -> Schema:
    return dict(bsonType="string", pattern=pattern, maxLength=limit)


def _choice(*values: str) -> Schema:
    return dict(bsonType="string", enum=list(values))


def _array(item: Schema, maximum: int = 128) -> Schema:
    return dict(bsonType="array", items=item, uniqueItems=True, minItems=1, maxItems=maximum)


def _object(required: str, **fields: Schema) -> Schema:
    result = dict(bsonType="object", properties=fields, additionalProperties=False)
    if required:
        result["required"] = required.split()
    return result


def _identity(*keys: str) -> Schema:
    return {"anyOf": [{"required": [key]} for key in keys]}


def _branch(field: str, value: str, required: str, exclude: str = "") -> Schema:
    rule = {"properties": {field: {"enum": [value]}}, "required": [field, *required.split()]}
    if exclude:
        rule["not"] = _identity(*exclude.split())
    return rule


OID = {"bsonType": "objectId"}
DATE = {"bsonType": "date"}
BOOL = {"bsonType": "bool"}
COUNT = {"bsonType": ["int", "long"], "minimum": 0}
POSITIVE = {"bsonType": ["int", "long"], "minimum": 1}
YEAR = {"bsonType": "int", "minimum": 1, "maximum": 9999}
SCORE = {"bsonType": ["int", "long", "double"], "minimum": 0, "maximum": 10}
QID = _text(r"^Q[1-9][0-9]*$")
MBID = _text(r"^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$")
COUNTRY = _text(r"^[A-Z]{2}$", 2)
LANGUAGE = _text(r"^[a-z]{2,3}$", 3)
PARTIAL_DATE = _text(r"^[0-9]{4}(?:-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12][0-9]|3[01]))?)?$")
SOURCES = _array(_choice("tmdb", "imdb", "wikidata", "open_library", "musicbrainz"), 5)


def _record(required: str, **fields: Schema) -> Schema:
    """Keep internal keys and permitted provenance separate from source payloads."""
    return _object(
        "_id created_at updated_at sources " + required,
        _id=OID, created_at=DATE, updated_at=DATE, sources=SOURCES, fetched_at=DATE,
        **fields,
    )


def _films() -> dict[str, Schema]:
    ratings = _object("", tmdb_rating=SCORE, imdb_rating=SCORE, tmdb_vote_count=COUNT,
                      imdb_vote_count=COUNT)
    financials = _object("", budget=COUNT, revenue=COUNT, currency=_text(r"^[A-Z]{3}$", 3))
    films = _record(
        "title", title=_text(), original_title=_text(), tmdb_id=POSITIVE,
        imdb_id=_text(r"^tt[0-9]{7,}$"), wikidata_id=QID, overview=_text(limit=10000),
        tagline=_text(), release_date=DATE, release_year=YEAR, runtime_minutes=POSITIVE,
        original_language=LANGUAGE, production_countries=_array(COUNTRY), adult=BOOL,
        genres=_array(_text(), 64), company_ids=_array(POSITIVE), collection_id=POSITIVE,
        poster_path=_text(), backdrop_path=_text(), ratings=ratings, financials=financials,
    ) | _identity("tmdb_id", "imdb_id")
    people = _record(
        "name", name=_text(), tmdb_id=POSITIVE, imdb_id=_text(r"^nm[0-9]{7,}$"),
        wikidata_id=QID, original_name=_text(), biography=_text(limit=20000),
        birthday=DATE, deathday=DATE, place_of_birth=_text(), profile_path=_text(),
        known_for_department=_text(),
    ) | _identity("tmdb_id", "imdb_id")
    director = {"properties": {"job": {"enum": ["Director"]},
                               "department": {"enum": ["Directing"]}}}
    credits = _record(
        "movie_id person_id relationship_id role credit_type",
        movie_id=OID, person_id=OID, relationship_id=_text(), credit_id=_text(),
        credit_type=_choice("cast", "crew"), role=_choice("cast", "crew", "director"),
        character=_text(), cast_order=COUNT, job=_text(), department=_text(),
    )
    credits["oneOf"] = [
        {"properties": {"role": {"enum": ["cast"]}, "credit_type": {"enum": ["cast"]}},
         "not": _identity("job", "department")},
        {"properties": {"credit_type": {"enum": ["crew"]}},
         "required": ["job", "department"], "not": _identity("character", "cast_order"),
         "oneOf": [{"properties": {"role": {"enum": ["director"]}}, "allOf": [director]},
                   {"properties": {"role": {"enum": ["crew"]}}, "not": director}]},
    ]
    return dict(movies=films, people=people, movie_credits=credits)


def _books() -> dict[str, Schema]:
    proof = _array(_choice("P144", "P31", "P345", "P4947"))
    proof["not"] = {"items": {"enum": ["P31", "P345", "P4947"]}}
    return {
        "books": _record(
            "title", title=_text(), wikidata_id=QID, open_library_id=_text(r"^OL[0-9]+W$"),
            first_publish_year=YEAR, kind=_text(), languages=_array(LANGUAGE),
        ) | _identity("open_library_id", "wikidata_id"),
        "book_editions": _record(
            "book_id open_library_edition_id title", book_id=OID, title=_text(),
            open_library_edition_id=_text(r"^OL[0-9]+M$"),
            isbn13=_array(_text(r"^97[89][0-9]{10}$")),
            languages=_array(LANGUAGE), published_date=PARTIAL_DATE, page_count=POSITIVE,
            publishers=_array(_text()),
        ),
        "authors": _record(
            "name", name=_text(), wikidata_id=QID, open_library_id=_text(r"^OL[0-9]+A$"),
            birth_date=PARTIAL_DATE, death_date=PARTIAL_DATE,
        ) | _identity("open_library_id", "wikidata_id"),
        "book_authorships": _record("book_id author_id", book_id=OID, author_id=OID),
        "movie_book_relations": _record(
            "movie_id book_id relation_type verification_status verified_at evidence",
            movie_id=OID, book_id=OID, relation_type=_choice("based_on"),
            verification_status=_choice("verified_adaptation"), verified_at=DATE,
            film_qid=QID, evidence=proof,
        ),
    }


def _music() -> dict[str, Schema]:
    targets = "soundtrack_id recording_id person_id artist_id composer_qid"
    relations = _record(
        "movie_id relation_type evidence", movie_id=OID,
        relation_type=_choice("album", "composer", "usage"),
        evidence=_array(_text(limit=100), 16), soundtrack_id=OID, recording_id=OID,
        person_id=OID, artist_id=OID, composer_qid=QID,
        method=_choice("cue_sheet", "film_credits"),
    )
    album = _branch("relation_type", "album", "soundtrack_id", "method")
    album["properties"]["evidence"] = {"items": {"enum": ["P406"]}}
    composer = _branch("relation_type", "composer", "", "soundtrack_id recording_id method")
    composer["properties"]["evidence"] = {"items": {"enum": ["P86", "Original Music Composer"]}}
    # Exactly one identity per link, even for composers with several known IDs.
    relations["allOf"] = [
        {"oneOf": [{"required": [key]} for key in targets.split()]},
        {"oneOf": [
            album,
            _branch("relation_type", "usage", "recording_id method"),
            composer,
        ]},
    ]
    return {
        "soundtracks": _record(
            "title", title=_text(), wikidata_id=QID, musicbrainz_release_group_id=MBID,
        ) | _identity("wikidata_id", "musicbrainz_release_group_id"),
        "soundtrack_releases": _record(
            "soundtrack_id musicbrainz_release_id title", soundtrack_id=OID,
            musicbrainz_release_id=MBID, title=_text(), release_date=PARTIAL_DATE,
            artist_ids=_array(OID),
        ),
        "artists": _record("name musicbrainz_artist_id", name=_text(),
                           musicbrainz_artist_id=MBID, wikidata_id=QID),
        "recordings": _record(
            "title musicbrainz_recording_id", title=_text(), musicbrainz_recording_id=MBID,
            artist_ids=_array(OID), duration_ms=COUNT,
            isrcs=_array(_text(r"^[A-Z]{2}[A-Z0-9]{3}[0-9]{7}$")),
        ),
        "tracks": _record(
            "release_id recording_id sequence", release_id=OID, recording_id=OID,
            sequence=POSITIVE, disc_number=POSITIVE, track_number=POSITIVE,
            title=_text(), duration_ms=COUNT, artist_ids=_array(OID),
        ),
        "movie_soundtrack_relations": relations,
    }


def _availability() -> dict[str, Schema]:
    observation = _record(
        "movie_id region observed_at status current review", movie_id=OID,
        region=COUNTRY, observed_at=DATE, last_verified_at=DATE, current=BOOL, review=BOOL,
        status=_choice(
            "available", "no_offers_found", "unsupported_region", "region_not_listed",
            "missing_provider_data", "invalid_provider_data", "conflicting_availability",
            "stale_observation", "api_error", "api_access_restricted", "unknown",
        ),
    )
    observation["anyOf"] = [
        {"properties": {"current": {"enum": [False]}}},
        {"properties": {"status": {"enum": ["available", "no_offers_found"]}},
         "required": ["last_verified_at"]},
    ]
    return {
        "watch_providers": _record(
            "provider_id provider_name", provider_id=POSITIVE, provider_name=_text(),
            logo_path=_text(),
        ),
        "availability_observations": observation,
        "movie_availability": _record(
            "observation_id watch_provider_id access_type", observation_id=OID,
            watch_provider_id=OID, access_type=_choice("flatrate", "rent", "buy", "free", "ads"),
            display_priority=COUNT,
        ),
    }


def _log() -> Schema:
    """Allow only the aggregate output of the validation stage."""
    result = _object(
        "_id run_id stage observed_at state ready checked clean review rejected",
        _id=OID, run_id=_text(r"^[a-zA-Z0-9_-]{1,64}$"), stage=_choice("validation"),
        observed_at=DATE, state=_choice("ready", "partial", "review", "blocked"),
        ready=BOOL, checked=COUNT, clean=COUNT, review=COUNT, rejected=COUNT,
        missing_sections=_array(_choice("people", "books", "music", "platforms"), 4),
        severity=_object("", critical=COUNT, error=COUNT, warning=COUNT),
    )
    result["oneOf"] = [
        {"properties": {"state": {"enum": ["ready"]}, "ready": {"enum": [True]},
                        "rejected": {"maximum": 0}, "review": {"maximum": 0},
                        "checked": {"minimum": 1}, "clean": {"minimum": 1},
                        "severity": {"properties": {key: {"maximum": 0} for key in
                                                    ("critical", "error", "warning")}}},
         "not": {"required": ["missing_sections"]}},
        {"properties": {"state": {"enum": ["partial", "review", "blocked"]},
                        "ready": {"enum": [False]}}},
    ]
    return result


def validators() -> dict[str, Schema]:
    """Return independent MongoDB $jsonSchema predicates for the 18 collections."""
    schemas = _films() | _books() | _music() | _availability() | {"etl_logs": _log()}
    return {name: {"$jsonSchema": deepcopy(schema)} for name, schema in schemas.items()}
