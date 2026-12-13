"""Register the opt-in marker for bounded TMDb integration tests."""

import pytest


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "tmdb_live: opt-in TMDb GET checks")
    config.addinivalue_line("markers", "imdb_local: opt-in IMDb archive test")
