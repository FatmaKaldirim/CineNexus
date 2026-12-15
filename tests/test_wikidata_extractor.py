"""Synthetic WDQS result sets and smoke orchestration."""

import pytest

from etl.config import Config
from etl.extract import wikidata_smoke
from etl.extract.wikidata_extractor import WikidataExtractor
from etl.utils.exceptions import ConfigurationError, DataValidationError
from etl.utils.wikidata_identifiers import ENTITY


def literal(value, **extras):
    return dict(type="literal", value=value, **extras)


def uri(item):
    return dict(type="uri", value=ENTITY + item)


def page(*rows):
    names = sorted({k for row in rows for k in row})
    return {"head": {"vars": names}, "results": {"bindings": list(rows)}}


def label(item, name, lang="tr"):
    return dict(item=uri(item), label=literal(name, **{"xml:lang": lang}))


def claim(item, prop, value):
    return dict(item=uri(item), prop=literal(prop), value=value)


def test_order_and_deduplication(wd):
    client, adapter = wd
    adapter.responses.extend([
        page(label("Q1", "A", "en"), label("Q1", "Çöl"), label("Q2", "Q2")),
        page(claim("Q1", "P144", uri("Q2")), claim("Q1", "P144", uri("Q3")),
             claim("Q1", "P144", uri("Q2")), claim("Q2", "P31", uri("Q4"))),
    ])
    with WikidataExtractor(client) as extractor:
        batch = extractor.extract_entities(["Q1", "Q1", "bad", "Q2"])
    a, bad, b = batch["records"]
    assert a["data"]["label"] == "Çöl" and b["data"]["label"] is None
    assert "missing_label" in b["quality_issues"] and bad["status"] == "failed"
    assert batch["summary"]["relationships"] == 2
    assert batch["summary"]["duplicates"] == 1 and len(adapter.calls) == 2
    assert not client._closed


@pytest.mark.parametrize("language,expected", [("tr,en", "Türkçe"), ("en,tr", "English")])
def test_profiles(wd, language, expected):
    client, adapter = wd
    adapter.responses.extend([page(label("Q1", "Türkçe"), label("Q1", "English", "en")),
                              page(claim("Q1", "P31", uri("Q5")))])
    row = WikidataExtractor(client).extract_book("Q1", profile="basic", language_order=language)
    assert row["data"]["label"] == expected and "P144" not in row["requested_properties"]


def test_statement_multiplicity(wd):
    client, adapter = wd
    row = dict(claim("Q1", "P2142", literal("100.05", datatype="decimal")),
               statement=uri("S1"), rank=uri("DeprecatedRank"), unit=uri("Q2"),
               upper=literal("101"), lower=literal("100"))
    adapter.responses.extend([
        page(label("Q1", "Film")), page(claim("Q1", "P31", uri("Q3"))),
        page(dict(row, ref=uri("R1")), dict(row, ref=uri("R2")),
             dict(row, statement=uri("S2"), prop=literal("P577"),
                  value=literal("2000"), precision=literal("9"), calendar=uri("Q4"))),
    ])
    result = WikidataExtractor(client).extract_movie("Q1", profile="full")
    statements = result["data"]["statements"]
    assert len(statements) == 2 and len(statements[ENTITY+"S1"]["ref"]) == 2
    assert statements[ENTITY+"S1"]["value"]["value"] == "100.05"
    assert statements[ENTITY+"S2"]["precision"]["value"] == "9"
    assert "check_date_precision" in result["quality_issues"]


def test_bad_binding_and_truncation(wd):
    client, adapter = wd
    adapter.responses.append(page({"item": literal("Q1")}, {"item": uri("Q2")}, {"item": uri("Q3")}))
    result = WikidataExtractor(client).extract_by_tmdb_movie_id(12, 2)
    assert result["data"]["candidates"] == ["Q2"]
    assert result["status"] == "partial_success" and result["truncated"]


def test_bounded_stream(wd, monkeypatch):
    client, adapter = wd
    monkeypatch.setattr(Config, "WIKIDATA_BATCH_SIZE", 1)
    client.limit = 1
    adapter.responses.append(page(label("Q1", "Film")))
    result = WikidataExtractor(client).extract_entities((f"Q{i}" for i in range(1, 5000)), 2)
    assert len(result["records"]) == 2 and len(adapter.calls) == 1
    assert result["summary"]["stop_reason"] == "budget"
    assert result["summary"]["partial_records"] == 1


def test_bad_profile(wd):
    with pytest.raises(DataValidationError):
        WikidataExtractor(wd[0]).extract_entity("Q1", profile="custom")


def test_smoke(wd, monkeypatch):
    client, adapter = wd
    monkeypatch.setattr(Config, "WIKIDATA_LIVE_TEST_ENABLED", False)
    with pytest.raises(ConfigurationError):
        wikidata_smoke.run_live_smoke()
    monkeypatch.setattr(Config, "WIKIDATA_LIVE_TEST_ENABLED", True)
    monkeypatch.setattr(wikidata_smoke, "WikidataClient", lambda **kwargs: client)
    adapter.responses.extend([
        page(dict(item=uri("Q1"))), page(label("Q1", "Film")),
        page(claim("Q1", "P144", uri("Q2"))), page(label("Q2", "Kitap")),
        page(claim("Q2", "P50", uri("Q3"))),
        page(dict(claim("Q2", "P50", uri("Q3")), statement=uri("S"), rank=uri("Rank"))),
        page(dict(item=uri("Q1"))),
    ])
    report = wikidata_smoke.run_live_smoke()
    assert report["status"] == "success" and report["reverse"] == ["Q1"]
    assert report["http_attempts"] == 7

def test_missing_label_budget(wd):
    client, adapter = wd
    client.limit = 1
    adapter.responses.append(page(label("Q1", "Q1")))
    result = WikidataExtractor(client).extract_entities(["Q1"])
    assert result["summary"]["stop_reason"] == "budget"
    assert result["records"][0]["data"]["label"] is None


def test_isolation(wd):
    client, adapter = wd
    for lang in ("tr", "en"):
        adapter.responses.extend([page(label("Q1", lang, lang)),
                                  page(claim("Q1", "P31", uri("Q5")))])
    extractor = WikidataExtractor(client)
    assert extractor.extract_movie("Q1", language_order="tr")["data"]["label"] == "tr"
    assert extractor.extract_book("Q1", profile="basic", language_order="en")["data"]["label"] == "en"
    assert len(adapter.calls) == 4
