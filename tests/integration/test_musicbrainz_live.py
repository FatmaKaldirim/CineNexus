"""Double opt-in MusicBrainz release search and lookup."""

import pytest

from etl.clients.musicbrainz_client import MusicBrainzClient
from etl.config import Config
from etl.extract.musicbrainz_extractor import MusicBrainzExtractor
from etl.utils.retry import RetryPolicy


@pytest.mark.musicbrainz_live
def test_musicbrainz_live(pytestconfig):
    if (not Config.MUSICBRAINZ_LIVE_TEST_ENABLED
            or pytestconfig.getoption("markexpr").strip() != "musicbrainz_live"):
        pytest.skip("Enable MusicBrainz explicitly.")
    with MusicBrainzClient(max_attempts=min(4, Config.MUSICBRAINZ_MAX_HTTP_ATTEMPTS),
                           retry_policy=RetryPolicy(max_retries=1, base_delay=3)) as client:
        source = MusicBrainzExtractor(client)
        result = source.extract_candidates("release", "Dune", artist="Hans Zimmer", maximum=5)
        rows = result["data"]["candidates"]
        print(len(rows), result["errors"], dict(client.stats))
        assert rows and result["status"] == "success"
        detail = source.extract_release(rows[0]["id"])
        data = detail["data"]
        print(detail["errors"], data.get("id"), data.get("title"), data.get("date"),
              len(data.get("media", [])), dict(client.stats))
        assert detail["status"] == "success" and data["id"] == rows[0]["id"]
