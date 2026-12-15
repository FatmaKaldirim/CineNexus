"""Explicit WDQS live check."""

import json

import pytest

from etl.config import Config
from etl.extract.wikidata_smoke import run_live_smoke


@pytest.mark.wikidata_live
def test_wikidata_live(pytestconfig: pytest.Config) -> None:
    if (pytestconfig.getoption("markexpr").strip() != "wikidata_live"
            or not Config.WIKIDATA_LIVE_TEST_ENABLED):
        pytest.skip("Select wikidata_live and enable WDQS explicitly.")
    report = run_live_smoke()
    print(json.dumps(report, ensure_ascii=True))
    assert report["http_attempts"] <= report["limit"] <= 10
    if report["status"] != "success":
        pytest.fail("Incomplete WDQS verification.", pytrace=False)
