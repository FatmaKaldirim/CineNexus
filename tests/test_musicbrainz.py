"""Offline MusicBrainz transport tests."""

from urllib.parse import parse_qs, urlsplit
from unittest.mock import Mock

import pytest

from etl.clients.musicbrainz_client import ENTITIES, MusicBrainzClient, mbid
from etl.config import Config
from etl.extract.musicbrainz_extractor import MusicBrainzExtractor
from etl.utils.exceptions import APIError, ConfigurationError, DataValidationError
from etl.utils.retry import RetryPolicy

ID = "01234567-1234-4321-8888-123456789012"


@pytest.fixture
def music(ol_http, monkeypatch):
    session, adapter = ol_http
    monkeypatch.setattr(Config, "MUSICBRAINZ_USER_AGENT", "Test/1 (https://example.org)")
    policy = RetryPolicy(max_retries=1, base_delay=0, jitter=False)
    with MusicBrainzClient(session=session, retry_policy=policy) as client:
        client.rate_limiter = Mock()
        yield client, adapter


@pytest.mark.parametrize("entity", ENTITIES)
def test_search(music, entity):
    client, adapter = music
    client.session.headers["Authorization"] = "secret"
    adapter.responses.append({"count": 1, "offset": 0, entity+"s": [{"id": ID}]})
    result = MusicBrainzExtractor(client).extract_candidates(entity, "Çöl")
    assert result["data"]["candidates"] == [{"id": ID}]
    request = adapter.calls[0][0]
    assert "secret" not in str(request.headers)
    assert "Çöl" in parse_qs(urlsplit(request.url).query)["query"][0]
    assert urlsplit(request.url).path == "/ws/2/" + entity


@pytest.mark.parametrize("bad", ["", None, True, "../", ID+"?key=x", "https://example.org"])
def test_id(bad):
    with pytest.raises(DataValidationError):
        mbid(bad)


def test_retry(music):
    client, adapter = music
    adapter.responses.extend([(503, {}, {}), {"id": ID, "title": "Test"}])
    with MusicBrainzExtractor(client) as extractor:
        record = extractor.extract_release(ID)
    assert client.rate_limiter.acquire.call_count == 2
    assert client.stats["retries"] == 1 and not client._closed
    assert "missing_media" in record["quality_issues"]


def test_partial(music):
    client, adapter = music
    adapter.responses.append({"count": 2, "offset": 0, "artists": [{"id": ID}, {}]})
    result = MusicBrainzExtractor(client).extract_candidates("artist", "test")
    assert result["status"] == "partial_success"


def test_budget(music):
    client, adapter = music
    client.limit = 1
    adapter.responses.append((503, {}, {}))
    for _ in range(2):
        with pytest.raises(APIError):
            client.lookup("artist", ID)
    assert len(adapter.calls) == 1


def test_unsafe(music):
    client, adapter = music
    with pytest.raises(ConfigurationError):
        client.get("https://other")
    with pytest.raises(DataValidationError):
        client.search("artist", " ", limit=True)
    assert not adapter.calls
