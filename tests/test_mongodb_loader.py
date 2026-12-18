"""Offline simulations of the small graph and the MongoDB write boundary."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from etl.load import mongodb_loader as loader
from etl.load.catalogue import Sample, film_labels, transform
from etl.utils.exceptions import DataValidationError, LoadError

AT = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def sample():
    credits = dict(cast=[], crew=[dict(id=42, name="Private name", job="Director",
                                      department="Directing")])
    options = dict(rent=[dict(provider_id=2, provider_name="Private service")])
    film = dict(id=1, imdb_id="tt0000001", title="Private title", credits=credits,
                watch_providers=dict(id=1, results=dict(TR=options)))
    local = dict(tconst="tt0000001", titleType="movie", primaryTitle="Private data")
    entities = {
        "Q1": dict(label="Verified", claims=dict(P31=["Q11424"], P4947=["1"], P57=["Q2"],
                   P345=["tt0000001"], P144=["Q3"], P406=["Q5"], P86=["Q6"])),
        "Q2": dict(label="Director", claims=dict(P4985=["42"])),
        "Q3": dict(label="Work", claims=dict(P31=["Q8261"], P50=["Q4"])),
        "Q4": dict(label="Author"),
        "Q5": dict(label="Score", claims=dict(P31=["Q482994"])),
        "Q6": dict(label="Composer", claims=dict(P434=["01234567-1234-1234-1234-123456789abc"])),
    }
    return Sample([film], [local], entities, AT)


class Cursor(list):
    def limit(self, count):
        return self[:count]


class Collection(list):
    def find(self, condition):
        return Cursor(d for d in self if any(
            all(d.get(k) == v for k, v in key.items()) for key in condition["$or"]))

    def update_one(self, query, update, upsert):
        for row in self:
            if all(row.get(k) == v for k, v in query.items()):
                if upsert:
                    return SimpleNamespace(upserted_id=None)
                row.update(update["$set"])
                return SimpleNamespace(modified_count=1)
        if upsert:
            doc = update["$setOnInsert"]
            self.insert_one(doc)
            return SimpleNamespace(upserted_id=doc["_id"])
        return SimpleNamespace(modified_count=0)

    def insert_one(self, data):
        self.append(deepcopy(data))


class MemoryDB(dict):
    name = "cinenexus"

    def __missing__(self, key):
        self[key] = Collection()
        return self[key]

    @property
    def etl_logs(self):
        return self["etl_logs"]

    def aggregate(self, pipeline):
        assert "$literal" in pipeline[0]["$documents"]
        return iter([])


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(loader, "check_indexes", lambda db: 18)
    return MemoryDB()


def test_dry_default(sample):
    db = MagicMock()
    result = loader.load(sample, db)
    assert result["state"] == "ready" and not result["written"]
    assert not db.mock_calls
    with pytest.raises(LoadError):
        loader.load(sample, db, write="yes")


def test_linked_projection(sample, db):
    result = loader.load(sample, db, write=True)
    assert result["inserted"] == 11
    assert "Private" not in str(db) and "Private" not in str(result)
    movie = db["movies"][0]
    assert movie["title"] == "Verified"
    assert movie["sources"] == ["wikidata"]
    assert db["movie_credits"][0]["person_id"] == db["people"][0]["_id"]
    assert db["movie_book_relations"][0]["movie_id"] == movie["_id"]
    assert db["movie_book_relations"][0]["book_id"] == db["books"][0]["_id"]
    assert db["book_authorships"][0]["author_id"] == db["authors"][0]["_id"]
    assert len(db["movie_soundtrack_relations"]) == 2
    assert len(db.etl_logs) == 1
    assert "movie_availability" not in db
    again = loader.load(sample, db, write=True)
    assert again["inserted"] == 0 and again["unchanged"] == 11
    assert len(db.etl_logs) == 2


@pytest.mark.parametrize("issue", ["empty", "director", "work", "missing_label", "partial",
                                   "conflict", "bad_reference", "invalid_album", "ambiguous"])
def test_invalid_evidence_never_writes(sample, db, issue):
    if issue == "empty":
        sample.imdb.clear()
    elif issue == "director":
        sample.entities["Q2"]["claims"]["P4985"] = ["999"]
    elif issue == "work":
        sample.entities["Q3"]["claims"]["P31"] = ["Q11424"]
    elif issue == "missing_label":
        del sample.entities["Q1"]["label"]
    elif issue == "partial":
        sample.films[0]["watch_providers"]["results"] = {}
    elif issue == "conflict":
        sample.entities["Q1"]["claims"]["P345"] = ["tt1234567"]
    elif issue == "bad_reference":
        sample.films[0]["credits"]["id"] = 3
    elif issue == "invalid_album":
        sample.entities["Q1"]["claims"]["P406"] = ["bad"]
    else:
        sample.entities["Q2"]["claims"]["P4985"].append("1")
    with pytest.raises(DataValidationError):
        loader.load(sample, db, write=True)
    assert not any(db.values())


def test_no_schema_bypass(db, sample):
    db.aggregate = lambda pipeline: iter([{"_id": 1}])
    with pytest.raises(LoadError):
        loader.load(sample, db, write=True)
    assert not any(db.values())


def test_existing_conflict(db, sample):
    db["movies"].append(dict(tmdb_id=1, wikidata_id="Q100", sources=["wikidata"]))
    with pytest.raises(LoadError):
        loader.load(sample, db, write=True)
    assert len(db["movies"]) == 1 and not db.etl_logs


def test_label_preference(sample):
    rows = [dict(item=dict(value="http://www.wikidata.org/entity/Q1"),
                 label={"value": lang, "xml:lang": lang}) for lang in ("tr", "en")]
    film_labels(dict(rows=rows, truncated=False), ["Q1"], sample.entities)
    assert sample.entities["Q1"]["label"] == "tr"
    assert transform(sample)["validation"]["ready"]
    with pytest.raises(DataValidationError):
        film_labels(dict(rows=rows, truncated=True), ["Q1"], sample.entities)


def test_newer_label_and_year_preserve_ids_and_unrelated_fields(sample, db):
    loader.load(sample, db, write=True)
    film = db["movies"][0]
    film["release_year"] = 2000
    original = deepcopy(film)
    sample.observed_at += timedelta(hours=1)
    sample.entities["Q1"]["label"] = "Revised"
    sample.entities["Q3"]["claims"]["P577"] = ["1965-01-01T00:00:00Z"]
    result = loader.load(sample, db, write=True)
    assert result["updated"] == 2 and not result["inserted"]
    assert db["books"][0]["first_publish_year"] == 1965
    assert film["title"] == "Revised" and film["release_year"] == 2000
    assert film["updated_at"] > original["updated_at"]
    for key in ("_id", "created_at"):
        assert film[key] == original[key]
    assert db["movie_credits"][0]["movie_id"] == film["_id"]
    assert loader.load(sample, db, write=True)["unchanged"] == 11


def test_stale_batch_and_stale_writer(sample, db):
    loader.load(sample, db, write=True)
    before = deepcopy(db)
    sample.entities["Q1"]["label"] = "Stale"
    with pytest.raises(LoadError, match="stale"):
        loader.load(sample, db, write=True)
    assert db == before
    sample.observed_at += timedelta(hours=1)
    db["movies"].update_one = lambda *a, **kw: SimpleNamespace(modified_count=0)
    with pytest.raises(LoadError, match="Concurrent"):
        loader.load(sample, db, write=True)
    assert db == before


def test_different_person_cannot_replace_existing_credit(sample, db):
    loader.load(sample, db, write=True)
    db["movie_credits"][0]["person_id"] = "bad"
    sample.observed_at += timedelta(hours=1)
    with pytest.raises(LoadError, match="identity"):
        loader.load(sample, db, write=True)


def test_replay_recovers_interrupted_run(db, sample):
    """A standalone server can fail after a parent is already durable."""
    from pymongo.errors import AutoReconnect

    writer = db["movie_book_relations"].update_one
    db["movie_book_relations"].update_one = MagicMock(side_effect=AutoReconnect())
    with pytest.raises(AutoReconnect):
        loader.load(sample, db, write=True)
    assert not db.etl_logs
    assert len(db["movies"]) == 1
    oid = db["movies"][0]["_id"]
    db["movie_book_relations"].update_one = writer
    result = loader.load(sample, db, write=True)
    assert result["unchanged"] > 0 and result["unchanged"] + result["inserted"] == 11
    assert len(db["movies"]) == 1 and db["movie_book_relations"][0]["movie_id"] == oid
    assert len(db.etl_logs) == 1


def test_joint_batch_does_not_duplicate_shared_entities(db, sample):
    film = deepcopy(sample.films[0])
    film.update(id=2, imdb_id="tt0000002")
    film["watch_providers"]["id"] = 2
    sample.films.append(film)
    sample.imdb.append(dict(tconst="tt0000002", titleType="movie"))
    other = deepcopy(sample.entities["Q1"])
    other["claims"].update(P345=["tt0000002"], P4947=["2"])
    sample.entities["Q7"] = other
    loader.load(sample, db, write=True)
    assert len(db["people"]) == len(db["books"]) == len(db["authors"]) == 1
    assert len(db["movies"]) == len(db["movie_book_relations"]) == 2
    assert len(db["movie_soundtrack_relations"]) == 4
@pytest.mark.parametrize("missing", [("P144",), ("P406",), ("P144", "P406", "P86")])
def test_absent_work_or_music_is_optional(sample, db, missing):
    for prop in missing:
        del sample.entities["Q1"]["claims"][prop]
    assert loader.load(sample, db, write=True)["written"]
    assert len(db["movies"]) == 1
    assert len(db["books"]) == int("P144" not in missing)
    assert len(db["soundtracks"]) == int("P406" not in missing)
