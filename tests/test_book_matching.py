"""Synthetic work, publication, identity and cardinality tests."""

from copy import deepcopy

import pytest

from etl.transform.book_matching import match_books, query
from etl.transform.book_matching_runner import collect, run

FILM = dict(tmdb_id=1, imdb_id="tt0000001")
WD = {"Q1": dict(claims=dict(P31=["Q11424"], P345=["tt0000001"], P4947=["1"], P144=["Q2"])),
      "Q2": dict(label="Same", claims=dict(P31=["Q8261"], P50=["Q3"], P577=["1965"], P648=["OL2W"])),
      "Q3": dict(label="Alex")}
ED = dict(key="/books/OL4M", works=[dict(key="/works/OL2W")], isbn_10=["0306406152"],
          publish_date="2016", languages=[dict(key="/languages/eng")])
GB = dict(id="Vol", volumeInfo=dict(industryIdentifiers=[
    dict(type="ISBN_13", identifier="9780306406157")], language="en"))
OL = dict(key="/works/OL2W", title="Same")


def test_verified():
    original = deepcopy(WD)
    graph = match_books(FILM, WD, ol_works=[OL], editions=[ED], volumes=[GB])
    assert graph["report"]["adaptations"] == graph["report"]["google_matches"] == 1
    assert graph["works"]["Q2"]["first_year"] == 1965
    assert query(graph, author="Q3", section="editions")[0]["date"] == "2016"
    assert query(graph, movie=1, work="Q2")[0]["status"] == "verified_adaptation"
    assert WD == original and graph["report"]["ol_matches"] == 1


@pytest.mark.parametrize("cls,kind", [("Q8261","novel"), ("Q49084","short_story"),
                                     ("Q149537","novella"), ("Q25379","play")])
def test_types(cls, kind):
    wd = deepcopy(WD)
    wd["Q2"]["claims"] = {"P31": [cls]}
    graph = match_books(FILM, wd)
    assert graph["works"]["Q2"]["kind"] == kind and not graph["authors"]


@pytest.mark.parametrize("cls,status", [("Q11424","non_literary_source"),
                                       ("Q482994","non_literary_source"),
                                       ("Q999","insufficient_evidence")])
def test_nonbook(cls,status):
    wd = deepcopy(WD)
    wd["Q2"]["claims"]["P31"] = [cls]
    graph = match_books(FILM, wd)
    assert not graph["adaptations"] and graph["report"]["review"][status] == 1


def test_many():
    wd = deepcopy(WD)
    wd["Q1"]["claims"]["P144"] += ["Q2","Q4"]
    wd["Q4"] = dict(label="Same", claims=dict(P31=["Q8261"], P50=["Q5"]))
    wd["Q5"] = dict(label="Alex")
    wd["Q6"] = dict(claims=dict(P31=["Q11424"], P4947=["2"], P144=["Q2"]))
    graph = match_books([FILM,dict(tmdb_id=2)], wd)
    assert len(query(graph,work="Q2")) == 2 and len(query(graph,movie=1)) == 2
    assert len(graph["authors"]) == 2
    assert len(query(graph,author="Q5",adapted_only=True,section="works")) == 1


def test_conflicts():
    assert match_books(FILM | dict(tmdb_id=2), WD)["review"][0][0] == "conflicting_match"
    assert match_books(FILM, WD | {"Q9": WD["Q1"]})["review"][0][0] == "ambiguous_match"
    graph = match_books(FILM, WD, ol_works=[OL | dict(first_publish_year=2000)])
    assert graph["report"]["ol_matches"] == 0 and graph["works"]["Q2"]["conflicts"] == ["year"]


def test_missing_isbn():
    graph = match_books(FILM, WD, editions=[ED | dict(isbn_10=[])], volumes=[GB])
    assert graph["report"]["google_matches"] == 0 and len(graph["editions"]) == 1


def test_languages():
    graph = match_books([], {}, editions=[ED,ED | dict(key="OL5M", languages=["tur"])], volumes=[GB])
    assert len(graph["editions"]) == 2 and graph["review"][0][0] == "ambiguous_match"


def test_no_title_join():
    assert not match_books(dict(tmdb_id=9,title="Same"), WD, ol_works=[OL])["adaptations"]


def test_empty():
    assert run(movies=[])["report"]["verified_pct"] is None


def test_failed():
    stats = dict(errors={}, attempts={})
    def broken(**kwargs):
        raise OSError("sensitive")
    collect("wikidata",broken,1,None,stats)
    assert "sensitive" not in str(stats) and stats["attempts"]["wikidata"] == 0


def test_repeat():
    assert match_books(FILM, WD)["works"] == match_books(FILM, WD)["works"]

def test_truncated_split():
    from etl.transform.book_matching_runner import load_items

    class Source:
        def get_entities(self, ids, props):
            return dict(truncated=len(ids)>1, rows=[dict(
                item={"value":"http://www.wikidata.org/entity/"+ids[0]},
                prop={"value":"P31"}, value={"value":"Q8261"})])
    data = {}
    load_items(Source(), ["Q1","Q2"], data, ("P31",))
    assert sorted(data) == ["Q1","Q2"]


def test_no_cross_link_for_different_open_library_id():
    graph = match_books(FILM,WD,ol_works=[OL | dict(key="OL3W")])
    assert graph["works"]["Q2"]["ol_id"] is None
    assert graph["review"][0][0] == "conflicting_match"
