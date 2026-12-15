"""Keep all catalog data in process. Emit only check outcomes."""

import pytest

from etl.clients.spotify_client import SpotifyClient
from etl.config import Config
from etl.extract.spotify_extractor import SpotifyExtractor, link
from etl.utils.exceptions import APIError

CASES = [
    ("Interstellar", "Hans Zimmer", 2014),
    ("Dune", "Hans Zimmer", 2021),
    ("Inception", "Hans Zimmer", 2010),
    ("The Lord of the Rings", "Howard Shore", None),
]


def check(source, film, composer, year):
    rows = source.extract_candidates("album", film=film, composer=composer, year=year)
    for album in rows["data"]["candidates"]:
        title = (album["name"] or "").lower()
        if (film.lower() not in title or not album["album_url"]
                or not any(a["name"] == composer for a in album["artists"])
                or (year and not (album["release_date"] or "").startswith(str(year)))):
            continue
        tracks = source.client.album_tracks(album["id"], limit=5)
        for row in tracks["items"]:
            if not isinstance(row, dict) or not link("track", row):
                continue
            detail = source.extract_entity("track", row["id"])["data"]
            if (detail["album_id"] == album["id"] and detail["album_url"] == album["album_url"]
                    and detail["spotify_url"] == link("track", row)
                    and any(a["name"] == composer for a in detail["artists"])):
                return "links_verified"
            return "inconsistent"
        return "no_track"
    return "no_candidate"


@pytest.mark.spotify_live
def test_spotify_live(pytestconfig):
    if (not Config.SPOTIFY_LIVE_TEST_ENABLED
            or pytestconfig.getoption("markexpr").strip() != "spotify_live"):
        pytest.skip("Spotify requires explicit selection.")
    outcomes = []
    cap = min(Config.SPOTIFY_LIVE_TEST_MAX_REQUESTS, Config.SPOTIFY_MAX_HTTP_ATTEMPTS)
    with SpotifyClient(max_attempts=cap) as client:
        source = SpotifyExtractor(client)
        for case in CASES:
            try:
                outcomes.append(check(source, *case))
            except APIError as exc:
                outcomes.append((exc.status_code, exc.error_code))
                break
        print(outcomes, dict(client.stats))
        if outcomes != ["links_verified"] * len(CASES):
            pytest.fail("Partial Spotify verification.", pytrace=False)
