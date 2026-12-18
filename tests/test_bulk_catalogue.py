"""Offline integration of streaming TSV selection, graph projection and resume."""

import gzip
from collections import Counter
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from bson import ObjectId

from etl import pipeline
from etl.extract.catalogue_links import Links
from etl.extract.imdb_catalogue import HEADERS, extract, read_selection, selection
from etl.load import bulk
from etl.load.mongodb_setup import _legacy_people
from etl.utils.exceptions import DataValidationError, LoadError
from etl.utils.file_utils import RawJSONStore

NOW = datetime(2025, 1, 1, tzinfo=UTC)


@pytest.fixture
def archives(tmp_path):
    rows = {key: [] for key in HEADERS}
    for i in range(1, 8):
        tt = f"tt{i:07}"
        rows["title.ratings"].append([tt, "8.3", str(100+i)])
        rows["title.basics"].append([
            tt, "movie" if i != 6 else "tvSeries", "Test " + str(i), r"\N",
            "1" if i == 7 else "0", "2001", r"\N", r"\N", "Action,Drama",
        ])
        rows["title.crew"].append([tt, "nm0000001", r"\N"])
        for n, part in enumerate(['["A"]', '["B"]', "invalid"], 1):
            rows["title.principals"].append([tt, str(n), "nm0000001", "actress", r"\N", part])
        rows["title.principals"].append([tt, "4", "nm0000002", "actor", r"\N", r"\N"])
    rows["name.basics"].append(["nm0000001", "Ada", "1972", r"\N", "actress", r"\N"])
    for key, fields in HEADERS.items():
        with gzip.open(tmp_path / (key+".tsv.gz"), "wt", encoding="utf8") as stream:
            for row in [fields.split(), *rows[key]]:
                stream.write("\t".join(row) + "\n")
    return tmp_path


def test_stream_more_than_three_and_replay(archives):
    path, info = selection(5, set(), root=archives, cache=archives)
    items = list(read_selection(path, 6))
    assert len(items) == info["available"] == 5
    assert info["issues"] == {"missing_name": 5, "invalid_character": 5, "repeated_credit": 10}
    assert items[0]["movie"]["title"] == "Test 5"
    assert "runtime_minutes" not in items[0]["movie"]
    director, actor = items[0]["credits"]
    assert director["role"] == "director"
    assert actor["character"] == "A / B" and actor["cast_order"] == 1
    assert selection(5, set(), root=archives, cache=archives) == (path, info)
    assert selection(5, {"tt0000001"}, root=archives, cache=archives)[0] != path


def test_archive_header_refused(archives):
    with gzip.open(archives / "name.basics.tsv.gz", "wb") as stream:
        stream.write(b"bad\n")
    with pytest.raises(DataValidationError):
        list(extract(archives, 4, set(), Counter()))


def edge(tt="tt0000005", film="Q1"):
    def term(value):
        return dict(type="uri", value="http://www.wikidata.org/entity/" + value)
    label = {"type": "literal", "xml:lang": "en", "value": "Work"}
    return dict(item=term(film), tt=dict(value=tt, type="literal"), target=term("Q2"),
                label=label, author=term("Q3"), writer=label)


def test_optional_edges_and_roles(archives):
    RawJSONStore(archives).write_json("works.json", dict(data=[edge()], at=NOW.isoformat()))
    links = Links(archives)
    batch = bulk.Batch(None, NOW)
    bulk.project(batch, tuple(extract(archives, 5, set(), Counter())), links)
    assert len(batch.ops["movies"]) == 5
    assert len(batch.ops["people"]) == 1
    assert len(batch.ops["movie_credits"]) == 10
    assert len(batch.ops["movie_book_relations"]) == len(batch.ops["book_authorships"]) == 1
    assert "soundtracks" not in batch.ops


@pytest.mark.parametrize("conflict", [edge(film="Q4"), edge(tt="tt0000004")])
def test_conflicting_aliases_quarantined(archives, conflict):
    RawJSONStore(archives).write_json("albums.json", dict(data=[edge(), conflict], at="test"))
    links = Links(archives)
    assert not links.films and not links.albums


def test_preserve_existing_fields_and_refuse_stale():
    old = dict(title="Başlık", sources=["wikidata"], fetched_at=NOW, updated_at=NOW,
               ratings={"tmdb_rating": 7}, tmdb_id=23)
    new = dict(title="English", sources=["imdb"], ratings={"imdb_rating": 8.1})
    later = NOW + timedelta(days=1)
    changed = bulk._merge(old, new, later, later)
    assert "title" not in changed
    assert changed["ratings"] == {"tmdb_rating": 7, "imdb_rating": 8.1}
    assert changed["sources"] == ["wikidata", "imdb"]
    assert not bulk._merge(old | changed, new, later, later)
    with pytest.raises(LoadError):
        bulk._merge(old, new, NOW, later)
    with pytest.raises(LoadError):
        bulk._merge(old, {"tmdb_id": 24}, later, later)


def test_no_checkpoint_after_partial_failure(archives):
    db = MagicMock()
    db["movies"].find.return_value = []
    batch = bulk.Batch(db, NOW)
    bulk.project(batch, tuple(extract(archives, 4, set(), Counter())), Links(archives))
    db["movies"].bulk_write.side_effect = LoadError("interrupted")
    with pytest.raises(LoadError):
        batch.commit("batch", 4)
    db.etl_logs.update_one.assert_not_called()


def test_resume_only_completed_chunks(archives, monkeypatch):
    db = MagicMock()
    db.name = "cinenexus"
    db.etl_logs.find_one.return_value = {"_id": ObjectId()}
    monkeypatch.setattr(bulk, "Links", lambda: Links(archives))
    monkeypatch.setattr(bulk, "check_indexes", lambda db: {})
    monkeypatch.setattr(bulk, "selection", lambda n, s: selection(
        n, s, root=archives, cache=archives))
    assert bulk.run(4, db, resume=True)["totals"] == {"resumed": 4}
    db["movies"].bulk_write.assert_not_called()


@pytest.mark.parametrize("args", [["--bulk", "--limit", "0"], ["--bulk", "--resume"],
                                  ["--bulk", "--movie", "1:Q1"], ["--bulk", "--live"],
                                  ["--refresh-links", "--write"], ["--bulk", "--limit", "100001"]])
def test_reject_bad_arguments(args):
    with pytest.raises(SystemExit):
        pipeline.main(args)


def test_offline_default(monkeypatch):
    monkeypatch.setattr(pipeline, "database", MagicMock(side_effect=AssertionError))
    monkeypatch.setattr(pipeline, "acquire", MagicMock(side_effect=AssertionError))
    run = MagicMock(return_value={})
    monkeypatch.setattr(pipeline, "run", run)
    assert pipeline.main(["--bulk", "--limit", "14000"]) == 0
    run.assert_called_once_with(14000)


def test_migrate_only_known_previous_schema():
    legacy = _legacy_people()["$jsonSchema"]
    assert "anyOf" not in legacy
    assert legacy["required"][-2:] == ["name", "tmdb_id"]
@pytest.mark.parametrize("complete", [True, False])
def test_download_publishes_only_verified_archives(tmp_path, complete):
    from etl.extract.imdb_archives import _download

    key = "title.ratings"
    data = gzip.compress(b"tconst\taverageRating\tnumVotes\ntt0000001\t6.2\t100\n")
    client = MagicMock()
    response = client.request.return_value.__enter__.return_value
    response.status_code = 200
    response.headers = {"Content-Length": str(len(data))}
    response.iter_content.return_value = [data if complete else data[:-1]]
    target = tmp_path / "title.ratings.tsv.gz"
    if complete:
        _download(client, key, target)
        assert target.read_bytes() == data
        with pytest.raises(FileExistsError):
            _download(client, key, target)
    else:
        with pytest.raises(DataValidationError):
            _download(client, key, target)
        assert not list(tmp_path.iterdir())


def test_fixed_link_templates():
    from etl.clients.wikidata_client import WikidataClient

    client = MagicMock()
    WikidataClient.catalogue_links(client, "albums")
    assert "P406" in client._select.call_args.args[1]
    WikidataClient.catalogue_links(client, "works")
    assert "wdt:P31 wd:Q7725634" in client._select.call_args.args[1]
    with pytest.raises(DataValidationError):
        WikidataClient.catalogue_links(client, "untrusted")
