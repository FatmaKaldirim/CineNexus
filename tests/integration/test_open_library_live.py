"""Explicit opt-in for the bounded Open Library public API verification."""

import json

import pytest

from etl.config import Config
from etl.extract.open_library_smoke import run_live_smoke


@pytest.mark.open_library_live
def test_open_library_read_only_smoke(pytestconfig: pytest.Config) -> None:
    if pytestconfig.getoption("markexpr").strip() != "open_library_live":
        pytest.skip("Select -m open_library_live to run the verification.")
    if not Config.OPEN_LIBRARY_LIVE_TEST_ENABLED:
        pytest.skip("OPEN_LIBRARY_LIVE_TEST_ENABLED is false.")
    report = run_live_smoke()
    print("Open Library smoke summary " + json.dumps(report, ensure_ascii=True))
    assert report["http_attempts"] <= min(15, Config.OPEN_LIBRARY_LIVE_TEST_MAX_REQUESTS)
    if report["status"] != "success":
        pytest.fail("Incomplete Open Library verification.", pytrace=False)
