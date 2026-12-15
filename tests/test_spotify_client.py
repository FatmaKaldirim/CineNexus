"""Offline Spotify tests with synthetic credentials only."""

import traceback
from unittest.mock import Mock

import pytest

from etl.clients.spotify_client import SpotifyClient
from etl.config import Config
from etl.utils.exceptions import APIError, ConfigurationError, DataValidationError
from etl.utils.retry import RetryPolicy

TOKEN = dict(access_token="fakeBearer", token_type="Bearer", expires_in=100)
ID = "x"*22


@pytest.fixture
def spotify(ol_http, monkeypatch):
    session, adapter = ol_http
    monkeypatch.setattr(Config, "SPOTIFY_CLIENT_ID", "fakeClient")
    monkeypatch.setattr(Config, "SPOTIFY_CLIENT_SECRET", "fakeSecret")
    limiter = Mock()
    monkeypatch.setattr("etl.clients.spotify_client.LIMITER", limiter)
    with SpotifyClient(session=session, clock=Mock(return_value=0),
                       retry_policy=RetryPolicy(max_retries=1, base_delay=0, jitter=False)) as c:
        yield c, adapter


@pytest.mark.parametrize("kind", ["track", "artist", "album"])
def test_auth_and_expiry(spotify, kind):
    c, a = spotify
    page = {kind+"s": {"items": []}}
    a.responses.extend([TOKEN, page, page, TOKEN, page])
    for now in (0, 10, 100):
        c._clock.return_value = now
        assert c.search(kind, "Çöl")["items"] == []
    assert c.stats["tokens"] == 2
    auth, get = [call[0] for call in a.calls[:2]]
    assert auth.method == "POST" and auth.body == "grant_type=client_credentials"
    assert auth.headers["Authorization"].startswith("Basic ")
    assert get.headers["Authorization"] == "Bearer fakeBearer"
    assert "fake" not in auth.url + get.url


@pytest.mark.parametrize("bad", ["", None, "bad\n"])
def test_credentials(spotify, monkeypatch, bad):
    monkeypatch.setattr(Config, "SPOTIFY_CLIENT_SECRET", bad)
    with pytest.raises(ConfigurationError):
        SpotifyClient()


@pytest.mark.parametrize("bad", [b"html", {}, dict(TOKEN, expires_in=True), (400, {}, {})])
def test_invalid_auth(spotify, bad):
    c, a = spotify
    a.responses.append(bad)
    with pytest.raises(APIError):
        c.search("album", "test")
    assert len(a.calls) == 1


@pytest.mark.parametrize("status", [401, 403, 404, 429, 500, 502, 503, 504])
def test_failure(spotify, status, caplog):
    c, a = spotify
    error = (status, {"error": "fakeBearer"}, {})
    a.responses.extend([TOKEN, error, TOKEN if status == 401 else error, error])
    with pytest.raises(APIError) as exc:
        c.get_detail("track", ID)
    assert len(a.calls) == (4 if status == 401 else 2 if status in (403, 404, 429) else 3)
    assert c._api.rate_limiter.acquire.call_count == len(a.calls)
    log = caplog.text + "".join(traceback.format_exception(exc.value))
    assert "fakeSecret" not in log and "fakeBearer" not in log


def test_budget(spotify):
    c, a = spotify
    c.limit = 2
    a.responses.extend([TOKEN, (503, {}, {})])
    with pytest.raises(APIError):
        c.album_tracks(ID)
    assert len(a.calls) == 2


def test_reauth(spotify):
    c, a = spotify
    a.responses.extend([TOKEN, (401, {}, {}), TOKEN, {"items": []}])
    assert c.album_tracks(ID)["items"] == []


@pytest.mark.parametrize("bad", ["../", "a", True, ID+"?"])
def test_id(spotify, bad):
    with pytest.raises(DataValidationError):
        spotify[0].get_detail("album", bad)
    assert not spotify[1].calls
