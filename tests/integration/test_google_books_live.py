"""Double opt-in for public Google Books metadata only."""

import json

import pytest

from etl.config import Config
from etl.extract.google_books_smoke import run_live_smoke


@pytest.mark.google_books_live
def test_google_books_live(pytestconfig: pytest.Config) -> None:
    if (pytestconfig.getoption("markexpr").strip() != "google_books_live"
            or not Config.GOOGLE_BOOKS_LIVE_TEST_ENABLED):
        pytest.skip("Select google_books_live and enable Google Books live verification.")
    report = run_live_smoke()
    print(json.dumps(report, ensure_ascii=True))
    assert report["http_attempts"] <= report["limit"] <= 15
    if report["status"] != "success":
        pytest.fail("Incomplete Google Books verification.", pytrace=False)
