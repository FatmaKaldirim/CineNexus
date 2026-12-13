"""Explicitly selected read-only TMDb integration verification."""

import json

import pytest

from etl.config import Config
from etl.extract.tmdb_extractor import run_live_smoke


@pytest.mark.tmdb_live
def test_tmdb_read_only_smoke(pytestconfig: pytest.Config) -> None:
    if pytestconfig.getoption("markexpr").strip() != "tmdb_live":
        pytest.skip("Select -m tmdb_live to run the live smoke test.")
    if not Config.TMDB_LIVE_TEST_ENABLED:
        pytest.skip("TMDB_LIVE_TEST_ENABLED is false.")

    report = run_live_smoke()
    print("TMDb smoke summary " + json.dumps(report, ensure_ascii=True))
    if report["http_attempts"] > report["http_attempt_budget"]:
        pytest.fail("TMDb attempt budget was exceeded.", pytrace=False)
    if report["status"] != "success":
        pytest.fail("Incomplete TMDb verification.", pytrace=False)
