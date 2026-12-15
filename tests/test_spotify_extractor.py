from unittest.mock import Mock

import pytest

from etl.extract.spotify_extractor import SpotifyExtractor, link
from etl.utils.exceptions import DataValidationError

ID = "x"*22
ROW = dict(type="track", id=ID)
URL = "https://open.spotify.com/track/" + ID


@pytest.mark.parametrize("url", ["javascript:a", URL+"z", URL.replace("track", "artist"),
                                 URL.replace("https", "http"), URL.replace(".com", ".com.evil")])
def test_invalid_url(url):
    assert link("track", dict(ROW, external_urls={"spotify": url})) is None


def test_links():
    assert link("track", ROW) is None
    assert link("track", dict(ROW, uri="spotify:track:"+ID)) == URL
    assert link("track", dict(ROW, external_urls={"spotify": URL+"?si=abc"})) == URL


def test_missing():
    client = Mock()
    client.get_detail.return_value = ROW
    result = SpotifyExtractor(client).extract_entity("track", ID)
    assert result["data"]["preview_url"] is None
    assert "missing_spotify_url" in result["quality_issues"]


def test_candidate():
    client = Mock()
    client.search.return_value = {"items": [ROW, dict(ROW, external_ids={"isrc": "USAAA1234567"}),
                                       dict(ROW, external_ids={"isrc": "GBBBB1234567"}), None]}
    result = SpotifyExtractor(client).extract_candidates("track", isrc="USAAA1234567")
    assert [x["evidence"] for x in result["data"]["candidates"]] == [
        "candidate", "exact_isrc", "isrc_conflict"]
    assert result["status"] == "partial_success"


def test_filters():
    client = Mock()
    client.search.return_value = {"items": []}
    source = SpotifyExtractor(client)
    source.extract_candidates("album", film="Dune", composer="Hans Zimmer", year=2021)
    client.search.assert_called_once_with("album", "album:Dune artist:Hans Zimmer year:2021")
    with pytest.raises(DataValidationError):
        source.extract_candidates("track", isrc="invalid")
