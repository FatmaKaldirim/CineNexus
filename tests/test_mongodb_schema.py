"""Offline checks of BSON shapes. These do not emulate a running MongoDB server."""

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from bson import BSON, Int64, ObjectId

from etl.load.mongodb_schema import REFERENCES, validators

AT = datetime(2026, 1, 2, tzinfo=UTC)
ID = ObjectId("000000000000000000000001")
OTHER = ObjectId("000000000000000000000002")
MBID = "00000000-1234-1234-1234-000000000001"
TYPES = {ObjectId: "objectId", int: "int", Int64: "long", datetime: "date", bool: "bool",
         str: "string", dict: "object", list: "array", float: "double"}
RULES = validators()
EXAMPLES = {
    "movies": dict(title="Film", imdb_id="tt1234567"),
    "people": dict(name="A", tmdb_id=42),
    "movie_credits": dict(movie_id=ID, person_id=OTHER, role="cast", credit_type="cast",
                          relationship_id="credit_1"),
    "books": dict(title="Work", wikidata_id="Q1"),
    "book_editions": dict(book_id=ID, open_library_edition_id="OL2M", title="Edition"),
    "authors": dict(name="Writer", open_library_id="OL3A"),
    "book_authorships": dict(book_id=ID, author_id=OTHER),
    "movie_book_relations": dict(movie_id=ID, book_id=OTHER, relation_type="based_on",
                                 verification_status="verified_adaptation", verified_at=AT,
                                 evidence=["P144", "P31"]),
    "soundtracks": dict(title="Album", musicbrainz_release_group_id=MBID),
    "soundtrack_releases": dict(title="Issue", soundtrack_id=ID, musicbrainz_release_id=MBID),
    "artists": dict(name="Artist", musicbrainz_artist_id=MBID),
    "recordings": dict(title="Song", musicbrainz_recording_id=MBID),
    "tracks": dict(release_id=ID, recording_id=OTHER, sequence=1),
    "movie_soundtrack_relations": dict(movie_id=ID, relation_type="album", soundtrack_id=OTHER,
                                       evidence=["P406"]),
    "watch_providers": dict(provider_id=5, provider_name="Example"),
    "availability_observations": dict(movie_id=ID, region="TR", observed_at=AT,
                                      status="no_offers_found", current=False, review=False),
    "movie_availability": dict(observation_id=ID, watch_provider_id=OTHER, access_type="rent"),
    "etl_logs": dict(run_id="run_1", stage="validation", observed_at=AT, state="partial",
                     ready=False, checked=1, clean=1, review=0, rejected=0),
}


def _accepts(value, rule):
    """Evaluate only the keywords used in this project on decoded BSON."""
    assert not set(rule) - {
        "bsonType", "enum", "pattern", "maxLength", "minimum", "maximum", "items",
        "uniqueItems", "minItems", "maxItems", "properties", "additionalProperties",
        "required", "anyOf", "allOf", "oneOf", "not",
    }
    if "bsonType" in rule:
        types = rule["bsonType"]
        if TYPES.get(type(value)) not in (types if isinstance(types, list) else [types]):
            return False
    if "enum" in rule and value not in rule["enum"]:
        return False
    if isinstance(value, dict):
        fields = rule.get("properties", {})
        if not set(rule.get("required", ())) <= value.keys():
            return False
        if not rule.get("additionalProperties", True) and value.keys() - fields.keys():
            return False
        if not all(_accepts(value[k], fields[k]) for k in fields.keys() & value.keys()):
            return False
    elif isinstance(value, list):
        if not rule.get("minItems", 0) <= len(value) <= rule.get("maxItems", len(value)):
            return False
        if rule.get("uniqueItems") and any(v in value[:i] for i, v in enumerate(value)):
            return False
        if not all(_accepts(v, rule.get("items", {})) for v in value):
            return False
    elif isinstance(value, str):
        if (len(value) > rule.get("maxLength", len(value))
                or not re.search(rule.get("pattern", ""), value)):
            return False
    elif type(value) in (float, int, Int64):
        if not rule.get("minimum", value) <= value <= rule.get("maximum", value):
            return False
    if "not" in rule and _accepts(value, rule["not"]):
        return False
    if "anyOf" in rule and not any(_accepts(value, sub) for sub in rule["anyOf"]):
        return False
    if "oneOf" in rule and sum(_accepts(value, sub) for sub in rule["oneOf"]) != 1:
        return False
    return all(_accepts(value, sub) for sub in rule.get("allOf", []))


def example(name):
    base = {"_id": ObjectId("000000000000000000000003")}
    if name != "etl_logs":
        source = {
            "movies": "imdb", "books": "wikidata", "authors": "open_library",
            "book_editions": "open_library", "book_authorships": "open_library",
            "movie_book_relations": "wikidata", "movie_soundtrack_relations": "wikidata",
            "soundtracks": "musicbrainz", "soundtrack_releases": "musicbrainz",
            "artists": "musicbrainz", "recordings": "musicbrainz", "tracks": "musicbrainz",
        }.get(name, "tmdb")
        base.update(created_at=AT, updated_at=AT, sources=[source])
    return base | EXAMPLES[name]


def accepts(name, document):
    return _accepts(BSON.encode(document).decode(), RULES[name]["$jsonSchema"])


@pytest.mark.parametrize("name", EXAMPLES)
def test_minimal_and_required(name):
    doc = example(name)
    assert accepts(name, doc)
    assert BSON.encode(RULES[name]).decode() == RULES[name]
    for key in RULES[name]["$jsonSchema"]["required"]:
        assert not accepts(name, {k: v for k, v in doc.items() if k != key}), key
        assert not accepts(name, doc | {key: None}), key
    assert not accepts(name, doc | {"_id": str(ID)})
    assert not accepts(name, doc | {"raw": {"token": "forbidden"}})


@pytest.mark.parametrize("name", EXAMPLES)
def test_bson_type_for_every_field(name):
    doc = example(name)
    for field, rule in RULES[name]["$jsonSchema"]["properties"].items():
        invalid = "true" if rule["bsonType"] == "bool" else True
        assert not accepts(name, doc | {field: invalid}), field
        assert not accepts(name, doc | {field: None}), field


def test_references_match_design_and_docs():
    docs = Path(__file__).resolve().parents[1] / "docs"
    plan = (docs / "mongodb_collections.md").read_text(encoding="utf8")
    schema = (docs / "mongodb_schema.md").read_text(encoding="utf8")
    table = plan.split("|---|---|---|---|", 1)[1].split("\n\n", 1)[0]
    planned = {}
    for line in table.strip().splitlines():
        name, _, _, refs = (part.strip() for part in line.strip("|").split("|"))
        planned[name] = set(refs.split(", ")) - {"—"}
    assert len(planned) == 18
    assert RULES.keys() == EXAMPLES.keys() == planned.keys()
    for i, (name, validator) in enumerate(RULES.items(), 1):
        section = schema.split(f"### {i}. {name}\n")[1].split("\n##", 1)[0]
        fields = validator["$jsonSchema"]["properties"]
        refs = {key for key, spec in fields.items()
                if key != "_id" and spec.get("items", spec)["bsonType"] == "objectId"}
        assert {REFERENCES[key] for key in refs} == planned[name]
        for field in fields:
            if field not in {"_id", "created_at", "updated_at", "sources", "fetched_at"}:
                assert f"| {field} |" in section


def test_independent_validators():
    first = validators()
    first["movies"]["$jsonSchema"]["properties"]["_id"].clear()
    assert validators() == RULES
    assert first["people"] == RULES["people"]


def test_film_identities_and_nested_values():
    film = example("movies")
    assert accepts("movies", film)
    del film["imdb_id"]
    assert not accepts("movies", film)
    film.update(tmdb_id=1, ratings=dict(imdb_rating=8.5, tmdb_vote_count=0),
                financials=dict(budget=2**34, currency="USD"), genres=["Drama"])
    assert accepts("movies", film)
    assert accepts("movies", film | {"imdb_id": "tt1234567"})


@pytest.mark.parametrize("name,change", [
    ("movie_book_relations", dict(evidence=["P31", "P345"])),
    ("movie_soundtrack_relations", dict(evidence=["title"])),
    ("movie_soundtrack_relations", dict(evidence=["P86"])),
    ("movies", dict(title="  ")), ("movies", dict(imdb_id="nm1234567")),
    ("movies", dict(runtime_minutes=0)), ("movies", dict(release_year=10000)),
    ("movies", dict(release_date="2020-01-01")), ("movies", dict(genres=["A", "A"])),
    ("movies", dict(ratings=dict(tmdb_rating=10.5))), ("movies", dict(ratings=dict(raw=1))),
    ("movies", dict(financials=dict(revenue=-1))), ("movies", dict(sources=["spotify"])),
    ("people", dict(imdb_id="tt1234567")), ("people", dict(tmdb_id=0)),
    ("movie_credits", dict(person_id=42)), ("movie_credits", dict(movie_id="film:tmdb:1")),
    ("movie_credits", dict(role="director")), ("movie_credits", dict(job="Writer")),
    ("books", dict(open_library_id="OL2M")), ("book_editions", dict(isbn13=["123"])),
    ("book_editions", dict(open_library_edition_id="OL2W")),
    ("movie_book_relations", dict(verification_status="candidate_match")),
    ("tracks", dict(artist_ids=[str(ID)])), ("tracks", dict(sequence=0)),
    ("recordings", dict(musicbrainz_recording_id="Q1")),
    ("soundtrack_releases", dict(release_date="2020-13")),
    ("movie_soundtrack_relations", dict(recording_id=ID)),
    ("movie_soundtrack_relations", dict(evidence=[])),
    ("movie_availability", dict(access_type="unconfirmed")),
    ("availability_observations", dict(region="tr")),
    ("availability_observations", dict(current=True)),
    ("availability_observations", dict(current=True, last_verified_at=AT, status="api_error")),
    ("etl_logs", dict(ready=True)), ("etl_logs", dict(error_message="raw")),
    ("etl_logs", dict(severity=dict(warning=-1))),
])
def test_invalid_changes(name, change):
    assert not accepts(name, example(name) | change)


def test_actor_and_director_are_two_credits():
    actor = example("movie_credits")
    director = dict(actor, role="director", credit_type="crew", job="Director",
                    department="Directing", relationship_id="credit_2")
    assert accepts("movie_credits", actor) and accepts("movie_credits", director)
    assert not accepts("movie_credits", dict(director, role="crew"))
    assert not accepts("movie_credits", dict(director, character="A"))


def test_music_target_alternatives():
    name = "movie_soundtrack_relations"
    row = example(name)
    del row["soundtrack_id"]
    row.update(relation_type="composer", evidence=["P86"])
    assert not accepts(name, row)
    for field, value in (("artist_id", ID), ("person_id", OTHER), ("composer_qid", "Q5")):
        assert accepts(name, row | {field: value})
    row.update(relation_type="usage", recording_id=OTHER, evidence=["film_credits"])
    assert not accepts(name, row)
    assert accepts(name, dict(row, method="film_credits"))


def test_observation_states_and_history():
    name = "availability_observations"
    old = example(name)
    current = dict(old, _id=OTHER, observed_at=datetime(2026, 1, 3, tzinfo=UTC),
                   current=True, last_verified_at=datetime(2026, 1, 3, tzinfo=UTC))
    assert accepts(name, current)
    assert accepts(name, dict(old, status="available"))
    assert accepts(name, dict(old, status="missing_provider_data", review=True))
    assert not accepts(name, dict(current, status="missing_provider_data"))


def test_ready_has_no_missing_sections_or_rejected_rows():
    row = dict(example("etl_logs"), ready=True, state="ready")
    assert accepts("etl_logs", row)
    assert not accepts("etl_logs", dict(row, missing_sections=["music"]))
    assert not accepts("etl_logs", dict(row, rejected=1))
    assert not accepts("etl_logs", dict(row, severity={"critical": 1}))
def test_people_need_at_least_one_source_id():
    person = example("people")
    del person["tmdb_id"]
    assert not accepts("people", person)
    assert accepts("people", dict(person, imdb_id="nm0000012"))
    assert not accepts("people", dict(person, imdb_id="nm42"))
