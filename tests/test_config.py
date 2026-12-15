"""Regression tests for the Stage 3.2 configuration contract."""

import os
import runpy
import shutil
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest

from etl.utils.exceptions import ConfigurationError

_CONFIG_PATH = Path(__file__).resolve().parents[1] / "etl" / "config.py"


@pytest.fixture
def config_loader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., type]:
    etl_dir = tmp_path / "project" / "etl"
    etl_dir.mkdir(parents=True)
    source = etl_dir / "config.py"
    shutil.copyfile(_CONFIG_PATH, source)

    working_dir = tmp_path / "working"
    working_dir.mkdir()
    (working_dir / ".env").write_text(
        "APP_NAME=wrong-working-directory\n", encoding="utf-8"
    )
    monkeypatch.chdir(working_dir)

    def load(
        environment: dict[str, str] | None = None, dotenv: str | None = None
    ) -> type:
        if dotenv is not None:
            path = etl_dir.parent / ".env"
            path.write_text(dotenv, encoding="utf-8")
        with patch.dict(os.environ, environment or {}, clear=True):
            return runpy.run_path(str(source))["Config"]

    return load


def test_default_values_and_missing_credentials(
    config_loader: Callable[..., type],
) -> None:
    config = config_loader()
    expected = {
        "APP_NAME": "CineNexus",
        "APP_ENV": "development",
        "DEBUG": False,
        "DEFAULT_LANGUAGE": "tr-TR",
        "DEFAULT_WATCH_REGION": "TR",
        "MONGO_URI": "mongodb://localhost:27017",
        "MONGO_DB_NAME": "cinenexus",
        "TMDB_API_KEY": "",
        "TMDB_ACCESS_TOKEN": "",
        "TMDB_BASE_URL": "https://api.themoviedb.org/3",
        "TMDB_IMAGE_BASE_URL": "https://image.tmdb.org/t/p/",
        "IMDB_DATASET_URL": "https://datasets.imdbws.com",
        "OPEN_LIBRARY_BASE_URL": "https://openlibrary.org",
        "OPEN_LIBRARY_COVERS_URL": "https://covers.openlibrary.org",
        "GOOGLE_BOOKS_API_KEY": "",
        "GOOGLE_BOOKS_BASE_URL": "https://www.googleapis.com/books/v1",
        "SPOTIFY_CLIENT_ID": "",
        "SPOTIFY_CLIENT_SECRET": "",
        "SPOTIFY_BASE_URL": "https://api.spotify.com/v1",
        "SPOTIFY_TOKEN_URL": "https://accounts.spotify.com/api/token",
        "WIKIDATA_BASE_URL": "https://www.wikidata.org",
        "WIKIDATA_SPARQL_URL": "https://query.wikidata.org/sparql",
        "MUSICBRAINZ_BASE_URL": "https://musicbrainz.org/ws/2",
        "MUSICBRAINZ_USER_AGENT": "CineNexus/1.0",
        "REQUEST_TIMEOUT": 30,
        "MAX_RETRIES": 3,
        "RETRY_DELAY": 2.0,
        "MAX_RETRY_DELAY": 60.0,
        "RETRY_JITTER": True,
        "RETRY_JITTER_MAX": 1.0,
        "ETL_BATCH_SIZE": 500,
        "ETL_INITIAL_MOVIE_LIMIT": 100,
        "IMDB_MIN_VOTES": 1000,
        "LOG_LEVEL": "INFO",
        "LOG_MAX_BYTES": 5_242_880,
        "LOG_BACKUP_COUNT": 5,
        "LOG_TO_CONSOLE": True,
        "LOG_TO_FILE": True,
    }
    for name, value in expected.items():
        actual = getattr(config, name)
        assert type(actual) is type(value)
        assert actual == value

    assert config.validate() == [
        "TMDB_ACCESS_TOKEN", "GOOGLE_BOOKS_API_KEY",
        "SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET",
    ]


def test_loads_project_dotenv_from_a_different_working_directory(
    config_loader: Callable[..., type], tmp_path: Path
) -> None:
    config = config_loader(dotenv=(
        "APP_NAME=dotenv-application\nDEBUG=YeS\nREQUEST_TIMEOUT=41\n"
        "MAX_RETRIES=0\nRETRY_DELAY=0.5\nETL_BATCH_SIZE=20\n"
        "ETL_INITIAL_MOVIE_LIMIT=10\nIMDB_MIN_VOTES=0\n"
        "MUSICBRAINZ_USER_AGENT=synthetic-agent\n"
    ))
    base = tmp_path / "project"
    raw = base / "data" / "raw"
    imdb = raw / "imdb"
    expected_paths = {
        "BASE_DIR": base,
        "ENV_FILE": base / ".env",
        "DATA_DIR": base / "data",
        "RAW_DATA_DIR": raw,
        "PROCESSED_DATA_DIR": base / "data" / "processed",
        "REFERENCE_DATA_DIR": base / "data" / "reference",
        "IMDB_DATA_DIR": imdb,
        "IMDB_BASICS_FILE": imdb / "title.basics.tsv.gz",
        "IMDB_RATINGS_FILE": imdb / "title.ratings.tsv.gz",
        "LOG_DIR": base / "logs",
        "LOG_FILE": base / "logs" / "cinenexus.log",
    }
    for name, path in expected_paths.items():
        actual = getattr(config, name)
        assert isinstance(actual, Path)
        assert actual == path

    assert config.APP_NAME == "dotenv-application"
    assert config.DEBUG is True
    assert type(config.REQUEST_TIMEOUT) is int and config.REQUEST_TIMEOUT == 41
    assert config.MAX_RETRIES == 0
    assert type(config.RETRY_DELAY) is float and config.RETRY_DELAY == 0.5
    assert config.ETL_BATCH_SIZE == 20
    assert config.ETL_INITIAL_MOVIE_LIMIT == 10
    assert config.IMDB_MIN_VOTES == 0
    assert config.MUSICBRAINZ_USER_AGENT == "synthetic-agent"
    config.validate()


def test_environment_overrides_dotenv_and_accepts_boundaries(
    config_loader: Callable[..., type],
) -> None:
    config = config_loader(
        environment={
            "APP_NAME": "process-application",
            "DEBUG": " off ",
            "REQUEST_TIMEOUT": "1",
            "MAX_RETRIES": "0",
            "RETRY_DELAY": "0",
            "ETL_BATCH_SIZE": "1",
            "ETL_INITIAL_MOVIE_LIMIT": "1",
            "IMDB_MIN_VOTES": "0",
            "TMDB_ACCESS_TOKEN": "synthetic",
            "GOOGLE_BOOKS_API_KEY": "synthetic",
            "SPOTIFY_CLIENT_ID": "synthetic",
            "SPOTIFY_CLIENT_SECRET": "synthetic",
        },
        dotenv="APP_NAME=dotenv-application\nDEBUG=true\n",
    )
    assert config.APP_NAME == "process-application"
    assert config.DEBUG is False
    assert config.REQUEST_TIMEOUT == 1
    assert config.MAX_RETRIES == 0
    assert type(config.RETRY_DELAY) is float and config.RETRY_DELAY == 0.0
    assert config.ETL_BATCH_SIZE == 1
    assert config.ETL_INITIAL_MOVIE_LIMIT == 1
    assert config.IMDB_MIN_VOTES == 0
    assert config.validate() == []


def test_lists_blank_required_settings_by_name(
    config_loader: Callable[..., type],
) -> None:
    config = config_loader(
        environment={
            "MONGO_URI": "", "MONGO_DB_NAME": " ", "SPOTIFY_CLIENT_ID": " "
        }
    )
    assert config.validate() == [
        "TMDB_ACCESS_TOKEN", "GOOGLE_BOOKS_API_KEY", "SPOTIFY_CLIENT_ID",
        "SPOTIFY_CLIENT_SECRET", "MONGO_URI", "MONGO_DB_NAME",
    ]
    assert config.OPEN_LIBRARY_BASE_URL == "https://openlibrary.org"


@pytest.mark.parametrize(
    "name",
    [
        "DEBUG", "REQUEST_TIMEOUT", "MAX_RETRIES", "RETRY_DELAY",
        "ETL_BATCH_SIZE", "ETL_INITIAL_MOVIE_LIMIT", "IMDB_MIN_VOTES",
    ],
)
def test_invalid_types_do_not_expose_input(
    config_loader: Callable[..., type], name: str
) -> None:
    invalid = "synthetic-invalid-value"
    with pytest.raises(ValueError, match=name) as caught:
        config_loader(environment={name: invalid})
    assert invalid not in str(caught.value)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("REQUEST_TIMEOUT", "0"),
        ("MAX_RETRIES", "-1"),
        ("RETRY_DELAY", "-0.1"),
        ("ETL_BATCH_SIZE", "0"),
        ("ETL_INITIAL_MOVIE_LIMIT", "0"),
        ("IMDB_MIN_VOTES", "-1"),
        ("RETRY_DELAY", "nan"),
        ("RETRY_DELAY", "inf"),
        ("RETRY_DELAY", "-inf"),
    ],
)
def test_invalid_ranges_raise(
    config_loader: Callable[..., type], name: str, value: str
) -> None:
    config = config_loader(environment={name: value})
    with pytest.raises(ValueError, match=name):
        config.validate()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MAX_RETRY_DELAY", "0"), ("MAX_RETRY_DELAY", "inf"),
        ("MAX_RETRY_DELAY", "nan"), ("RETRY_JITTER_MAX", "-1"),
        ("RETRY_JITTER_MAX", "inf"), ("RETRY_JITTER_MAX", "nan"),
        ("LOG_MAX_BYTES", "0"), ("LOG_BACKUP_COUNT", "-1"),
        ("LOG_LEVEL", "VERBOSE"),
    ],
)
def test_retry_and_logging_ranges(
    config_loader: Callable[..., type], name: str, value: str
) -> None:
    config = config_loader(environment={name: value})
    with pytest.raises(ValueError, match=name):
        config.validate()


@pytest.mark.parametrize(
    "name", ["RETRY_JITTER", "LOG_TO_CONSOLE", "LOG_TO_FILE"]
)
def test_new_boolean_settings(
    config_loader: Callable[..., type], name: str
) -> None:
    assert getattr(config_loader(environment={name: " off "}), name) is False
    with pytest.raises(ValueError, match=name):
        config_loader(environment={name: "invalid-boolean"})


def test_log_level_is_normalized(config_loader: Callable[..., type]) -> None:
    config = config_loader(environment={"LOG_LEVEL": " warning "})
    config.validate_logging()
    assert config.LOG_LEVEL == "WARNING"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("TMDB_REQUESTS_PER_SECOND", "0"),
        ("TMDB_REQUESTS_PER_SECOND", "nan"),
        ("TMDB_REQUESTS_PER_SECOND", "inf"),
        ("TMDB_REQUESTS_PER_SECOND", "5e-324"),
        ("TMDB_MAX_PAGES", "0"),
        ("TMDB_MAX_PAGES", "501"),
        ("TMDB_LIVE_TEST_MAX_REQUESTS", "0"),
        ("TMDB_DEFAULT_EXTRACTION_PROFILE", "unknown"),
    ],
)
def test_invalid_tmdb_settings(
    config_loader: Callable[..., type], name: str, value: str
) -> None:
    config = config_loader(environment={name: value})
    with pytest.raises(ValueError, match=name):
        config.validate_tmdb()


@pytest.mark.parametrize(
    "name",
    [
        "TMDB_INCLUDE_ADULT",
        "TMDB_USE_APPEND_TO_RESPONSE",
        "TMDB_LIVE_TEST_ENABLED"
    ],
)
def test_tmdb_boolean_settings(
    config_loader: Callable[..., type],
    name: str
) -> None:
    assert getattr(config_loader(environment={name: "yes"}), name) is True
    with pytest.raises(ValueError, match=name):
        config_loader(environment={name: "unknown"})


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("IMDB_CHUNK_SIZE", "0"),
        ("IMDB_CHUNK_SIZE", "1000001"),
        ("IMDB_TOP_RATED_LIMIT", "-1"),
        ("IMDB_MAX_LOOKUP_IDS", "0"),
        ("IMDB_VALIDATION_SAMPLE_SIZE", "100001"),
        ("IMDB_MIN_VOTES", "-1"),
        ("IMDB_TITLE_TYPES", ""),
        ("IMDB_TITLE_TYPES", "movie,,short"),
        ("IMDB_TITLE_TYPES", "movie,unknown-Type"),
    ],
)
def test_invalid_imdb_settings(
    config_loader: Callable[..., type], name: str, value: str,
) -> None:
    config = config_loader(environment={name: value})
    with pytest.raises(ValueError, match=name):
        config.validate_imdb()


def test_imdb_settings_parse_lists_booleans_and_counts(
    config_loader: Callable[..., type],
) -> None:
    config = config_loader(environment={
        "IMDB_TITLE_TYPES": "movie, short, tvMovie",
        "IMDB_CHUNK_SIZE": "2000",
        "IMDB_INCLUDE_ADULT": "yes",
        "IMDB_LOCAL_TEST_ENABLED": "false",
    })
    config.validate_imdb()
    assert config.IMDB_TITLE_TYPES == ("movie", "short", "tvMovie")
    assert config.IMDB_CHUNK_SIZE == 2000
    assert config.IMDB_INCLUDE_ADULT is True
    assert config.IMDB_LOCAL_TEST_ENABLED is False


@pytest.mark.parametrize(
    "key", ["IMDB_INCLUDE_ADULT", "IMDB_LOCAL_TEST_ENABLED"]
)
def test_invalid_imdb_boolean(
    config_loader: Callable[..., type], key: str,
) -> None:
    with pytest.raises(ValueError, match=key):
        config_loader(environment={key: "unknown"})


@pytest.mark.parametrize(("name", "value"), [
    ("OPEN_LIBRARY_REQUESTS_PER_SECOND", float("nan")),
    ("OPEN_LIBRARY_REQUESTS_PER_SECOND", float("inf")),
    ("OPEN_LIBRARY_REQUESTS_PER_SECOND", 0),
    ("OPEN_LIBRARY_REQUESTS_PER_SECOND", 3),
    ("OPEN_LIBRARY_REQUESTS_PER_SECOND", True),
    ("OPEN_LIBRARY_USER_AGENT", ""),
    ("OPEN_LIBRARY_USER_AGENT", "CineNexus\r\nInvalid"),
    ("OPEN_LIBRARY_USER_AGENT", "CineNexus/ç"),
    ("OPEN_LIBRARY_SEARCH_LIMIT", 0),
    ("OPEN_LIBRARY_MAX_PAGES", 21),
    ("OPEN_LIBRARY_MAX_EDITIONS", 101),
    ("OPEN_LIBRARY_MAX_AUTHORS", 21),
    ("OPEN_LIBRARY_MAX_AUTHOR_WORKS", 101),
    ("OPEN_LIBRARY_DEFAULT_EXTRACTION_PROFILE", "custom"),
    ("OPEN_LIBRARY_MAX_HTTP_ATTEMPTS_PER_RUN", 1001),
    ("OPEN_LIBRARY_LIVE_TEST_ENABLED", "false"),
    ("OPEN_LIBRARY_LIVE_TEST_MAX_REQUESTS", 16),
])
def test_open_library_config_rejects_invalid_settings(config_loader, monkeypatch, name, value):
    config = config_loader()
    monkeypatch.setattr(config, name, value)
    with pytest.raises(ConfigurationError):
        config.validate_open_library()


def test_open_library_config_is_independent(config_loader):
    config = config_loader()
    assert config.TMDB_ACCESS_TOKEN == config.GOOGLE_BOOKS_API_KEY == ""
    assert config.SPOTIFY_CLIENT_SECRET == ""
    assert config.OPEN_LIBRARY_LIVE_TEST_ENABLED is False
    assert config.validate_open_library() is None

@pytest.mark.parametrize("suffix,value", [
    ("REQUESTS_PER_SECOND", float("nan")), ("REQUESTS_PER_SECOND", float("inf")),
    ("REQUESTS_PER_SECOND", 0), ("SEARCH_LIMIT", 41), ("SEARCH_LIMIT", True),
    ("MAX_PAGES", 0), ("MAX_ISBN_CANDIDATES", -1), ("LIVE_TEST_MAX_REQUESTS", 16),
    ("DEFAULT_ORDER_BY", "oldest"), ("DEFAULT_PRINT_TYPE", "movie"),
    ("DEFAULT_EXTRACTION_PROFILE", "custom"), ("LIVE_TEST_ENABLED", "false"),
    ("MAX_HTTP_ATTEMPTS_PER_RUN", 0),
])
def test_books_limits(config_loader, suffix, value):
    config = config_loader()
    config.validate_google_books()
    setattr(config, "GOOGLE_BOOKS_" + suffix, value)
    with pytest.raises(ConfigurationError):
        config.validate_google_books()

@pytest.mark.parametrize("key,bad", [
    ("USER_AGENT", "x\ny"), ("SPARQL_URL", "https://example.org/sparql"),
    ("BASE_URL", "http://www.wikidata.org"), ("REQUESTS_PER_SECOND", float("nan")),
    ("REQUESTS_PER_SECOND", float("inf")), ("REQUESTS_PER_SECOND", 0),
    ("BATCH_SIZE", True), ("MAX_RESULTS", -1), ("DEFAULT_LANGUAGES", "en, tr"),
    ("DEFAULT_EXTRACTION_PROFILE", "unknown"), ("MAX_HTTP_ATTEMPTS_PER_RUN", 0),
    ("LIVE_TEST_ENABLED", 1), ("LIVE_TEST_MAX_REQUESTS", 11),
])
def test_wikidata_settings(config_loader, key, bad):
    config = config_loader()
    config.validate_wikidata()
    setattr(config, "WIKIDATA_" + key, bad)
    with pytest.raises(ConfigurationError):
        config.validate_wikidata()
