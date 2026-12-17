"""Register opt-in integration checks."""

import pytest


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "tmdb_live: opt-in TMDb GET checks")
    config.addinivalue_line("markers", "imdb_local: opt-in IMDb archive test")
    config.addinivalue_line("markers", "open_library_live: opt-in public Open Library checks")
    config.addinivalue_line("markers", "google_books_live: bounded Books GET checks")
    config.addinivalue_line("markers", "wikidata_live: bounded WDQS verification")
    config.addinivalue_line("markers", "musicbrainz_live: public MusicBrainz metadata")
    config.addinivalue_line("markers", "spotify_live: bounded Spotify catalog check")
    config.addinivalue_line("markers", "mongodb_local: read-only local catalogue checks")
    config.addinivalue_line("markers", "backend_local: opt-in read-only catalogue HTTP tests")
    config.addinivalue_line("markers", "accounts_local: isolated local membership browser flow")
