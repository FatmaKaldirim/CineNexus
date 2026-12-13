"""Explicitly selected IMDb archive verification without network access."""

import json

import pytest

from etl.config import Config
from etl.extract.imdb_smoke import run_local_smoke


@pytest.mark.imdb_local
def test_imdb_local_archives(pytestconfig: pytest.Config) -> None:
    if pytestconfig.getoption("markexpr").strip() != "imdb_local":
        pytest.skip("Select -m imdb_local to verify the real IMDb archives.")
    if not Config.IMDB_LOCAL_TEST_ENABLED:
        pytest.skip("IMDB_LOCAL_TEST_ENABLED is false.")
    report = run_local_smoke()
    print("IMDb local summary " + json.dumps(report, ensure_ascii=True))
    if report["status"] != "success":
        pytest.fail("Incomplete IMDb archive verification.", pytrace=False)
