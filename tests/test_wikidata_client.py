"""WDQS template and transport boundaries."""

import traceback
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
from requests.exceptions import ConnectionError, SSLError, Timeout

from etl.clients.wikidata_client import WikidataClient
from etl.config import Config
from etl.utils.exceptions import APIError, ConfigurationError, DataValidationError
from etl.utils.wikidata_identifiers import from_uri

EMPTY = {"head": {"vars": ["item"]}, "results": {"bindings": []}}


@pytest.mark.parametrize("bad", ["Q0", "Q01", "Q-1", "q1", " Q1", "Q1\n", "Q1#",
                                 "Q1 } UNION {", "Q1/../", "https://x/Q1", "Q"+"1"*19,
                                 None, True, 1])
def test_qid(wd, bad):
    client, adapter = wd
    with pytest.raises(DataValidationError):
        client.get_entity(bad)
    assert not adapter.calls


@pytest.mark.parametrize("method,args", [
    ("find_by_imdb_id", ("nm0000001",)), ("find_by_imdb_id", ('tt0000001"',)),
    ("find_by_tmdb_movie_id", (True,)), ("find_by_tmdb_movie_id", (-1,)),
    ("get_entities", (["Q1"], ("P999",))), ("get_entities", (["Q1"], ("P31}",))),
    ("get_labels", (["Q1"], 'en") SERVICE')), ("get_labels", ([],)),
    ("get_based_on", ("Q1", 0)), ("get_adaptations", ("Q1", True)),
])
def test_parameters(wd, method, args):
    client, adapter = wd
    with pytest.raises(DataValidationError):
        getattr(client, method)(*args)
    assert not adapter.calls


def test_url_headers_ownership(wd, monkeypatch):
    client, adapter = wd
    assert not adapter.calls
    client.session.headers.update({"Authorization": "Bearer secret", "X-API-Key": "secret"})
    client.session.cookies.set("test", "secret")
    adapter.responses.append(EMPTY)
    assert not client.find_by_imdb_id("tt0000001")["rows"]
    req, opts = adapter.calls[0]
    assert req.url.split("?")[0] == "https://query.wikidata.org/sparql"
    assert req.method == "GET" and opts["verify"] is True
    assert req.headers["Accept"] == "application/sparql-results+json"
    assert req.headers["User-Agent"] == Config.WIKIDATA_USER_AGENT
    assert "secret" not in str(req.headers)
    query = parse_qs(urlsplit(req.url).query)["query"][0]
    assert 'wdt:P345 "tt0000001"' in query and "LIMIT" in query
    with pytest.raises(ConfigurationError):
        client.get("https://other")
    monkeypatch.setattr(client.session, "close", Mock())
    client.close()
    client.session.close.assert_not_called()


def test_shared_limiter_and_contact(wd, monkeypatch):
    with WikidataClient() as first, WikidataClient() as second:
        assert first.rate_limiter is second.rate_limiter
    assert first._closed
    monkeypatch.setattr(Config, "WIKIDATA_USER_AGENT", "CineNexus/1.0")
    with pytest.raises(ConfigurationError):
        WikidataClient()


@pytest.mark.parametrize("value", ["https://example.org/entity/Q1",
                                   "http://www.wikidata.org/entity/Q1?x", "Q1"])
def test_uri(value):
    with pytest.raises(DataValidationError):
        from_uri(value)


@pytest.mark.parametrize("bad", [b"<html>error", {}, [], {"head": {}},
                                 {"head": {"vars": []}, "results": {"bindings": []}},
                                 {"head": {"vars": ["item"]}, "results": {"bindings": {}}}])
def test_invalid_json(wd, bad):
    client, adapter = wd
    adapter.responses.append(bad)
    with pytest.raises(APIError):
        client.get_based_on("Q1")


@pytest.mark.parametrize("failure", [302, 400, 401, 403, 404, 414, 429, 500, 503, 504,
                                     SSLError("private"), Timeout("private"), ConnectionError("private")])
def test_no_replay(wd, failure, caplog):
    client, adapter = wd
    adapter.responses.append((failure, b"private", {"Retry-After": "120",
                              "Location": "https://other.invalid"}) if isinstance(failure, int) else failure)
    with pytest.raises(APIError) as exc:
        client.get_based_on("Q1")
    assert len(adapter.calls) == 1
    output = caplog.text + "".join(traceback.format_exception(exc.value))
    assert "private" not in output and Config.WIKIDATA_USER_AGENT not in output
    assert "query=" not in output


def test_retry_budget(wd):
    client, adapter = wd
    client.limit = 2
    client.rate_limiter = Mock()
    adapter.responses.extend([(502, {}, {}), EMPTY])
    client.get_adaptations("Q2")
    with pytest.raises(APIError):
        client.get_adaptations("Q3")
    assert client.stats["retry_count"] == 1
    assert client.rate_limiter.acquire.call_count == len(adapter.calls) == 2

def test_defers_overload(wd):
    client, adapter = wd
    adapter.responses.append((429, {}, {"Retry-After": "90"}))
    for _ in range(2):
        with pytest.raises(APIError):
            client.get_based_on("Q12")
    assert client.retry_after == 90 and len(adapter.calls) == 1


def test_reject_ambient_query(wd):
    client, adapter = wd
    client.session.params["access_token"] = "private"
    with pytest.raises(ConfigurationError):
        client.get_based_on("Q12")
    assert not adapter.calls


def test_empty_lookup(wd):
    client, adapter = wd
    adapter.responses.append(EMPTY)
    assert client.find_by_tmdb_movie_id(123) == dict(rows=[], quality_issues=[], truncated=False)
