"""Central configuration for the CineNexus ETL and data-source clients."""

import os
from math import isfinite
from pathlib import Path

from dotenv import load_dotenv

from etl.utils.exceptions import ConfigurationError

_BASE_DIR = Path(__file__).resolve().parents[1]
_ENV_FILE = _BASE_DIR / ".env"
load_dotenv(dotenv_path=_ENV_FILE, override=False)


def _read_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default

    normalized = value.strip().lower()
    if normalized in {"true", "1", "yes", "on"}:
        return True
    if normalized in {"false", "0", "no", "off"}:
        return False
    raise ConfigurationError(
        f"{name} must be true/false, 1/0, yes/no, or on/off."
    )


def _read_number[Number: (int, float)](name: str, default: Number) -> Number:
    value = os.getenv(name)
    if value is None:
        return default

    number_type = type(default)
    try:
        return number_type(value)
    except ValueError:
        raise ConfigurationError(
            f"{name} must be a valid {number_type.__name__}."
        ) from None


class Config:
    """Settings from the process environment and the project's .env file."""

    BASE_DIR = _BASE_DIR
    ENV_FILE = _ENV_FILE
    DATA_DIR = BASE_DIR / "data"
    RAW_DATA_DIR = DATA_DIR / "raw"
    PROCESSED_DATA_DIR = DATA_DIR / "processed"
    REFERENCE_DATA_DIR = DATA_DIR / "reference"

    APP_NAME = os.getenv("APP_NAME", "CineNexus")
    APP_ENV = os.getenv("APP_ENV", "development")
    DEBUG = _read_bool("DEBUG", False)
    DEFAULT_LANGUAGE = os.getenv("DEFAULT_LANGUAGE", "tr-TR")
    DEFAULT_WATCH_REGION = os.getenv("DEFAULT_WATCH_REGION", "TR")

    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "cinenexus")

    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
    JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES = _read_number("ACCESS_TOKEN_EXPIRE_MINUTES", 60)

    TMDB_API_KEY = os.getenv("TMDB_API_KEY", "")
    TMDB_ACCESS_TOKEN = os.getenv("TMDB_ACCESS_TOKEN", "")
    TMDB_BASE_URL = os.getenv("TMDB_BASE_URL", "https://api.themoviedb.org/3")
    TMDB_IMAGE_BASE_URL = os.getenv(
        "TMDB_IMAGE_BASE_URL", "https://image.tmdb.org/t/p/"
    )
    TMDB_REQUESTS_PER_SECOND = _read_number("TMDB_REQUESTS_PER_SECOND", 4.0)
    TMDB_MAX_PAGES = _read_number("TMDB_MAX_PAGES", 5)
    TMDB_INCLUDE_ADULT = _read_bool("TMDB_INCLUDE_ADULT", False)
    TMDB_USE_APPEND_TO_RESPONSE = _read_bool(
        "TMDB_USE_APPEND_TO_RESPONSE",
        True
    )
    TMDB_DEFAULT_EXTRACTION_PROFILE = os.getenv(
        "TMDB_DEFAULT_EXTRACTION_PROFILE", "standard"
    ).strip().lower()
    TMDB_LIVE_TEST_ENABLED = _read_bool("TMDB_LIVE_TEST_ENABLED", False)
    TMDB_LIVE_TEST_MAX_REQUESTS = _read_number(
        "TMDB_LIVE_TEST_MAX_REQUESTS",
        20
    )
    TMDB_API_PAGE_LIMIT = 500

    IMDB_DATASET_URL = os.getenv(
        "IMDB_DATASET_URL", "https://datasets.imdbws.com"
    )
    IMDB_DATA_DIR = RAW_DATA_DIR / "imdb"
    IMDB_BASICS_FILE = IMDB_DATA_DIR / "title.basics.tsv.gz"
    IMDB_RATINGS_FILE = IMDB_DATA_DIR / "title.ratings.tsv.gz"
    IMDB_CHUNK_SIZE = _read_number("IMDB_CHUNK_SIZE", 100_000)
    IMDB_TITLE_TYPES = tuple(
        item.strip() for item in os.getenv(
            "IMDB_TITLE_TYPES",
            "movie"
        ).split(",")
    )
    IMDB_INCLUDE_ADULT = _read_bool("IMDB_INCLUDE_ADULT", False)
    IMDB_TOP_RATED_LIMIT = _read_number("IMDB_TOP_RATED_LIMIT", 100)
    IMDB_MAX_LOOKUP_IDS = _read_number("IMDB_MAX_LOOKUP_IDS", 1000)
    IMDB_VALIDATION_SAMPLE_SIZE = _read_number(
        "IMDB_VALIDATION_SAMPLE_SIZE", 1000
    )
    IMDB_LOCAL_TEST_ENABLED = _read_bool("IMDB_LOCAL_TEST_ENABLED", False)
    IMDB_MAX_CHUNK_SIZE = 1_000_000
    IMDB_MAX_RESULT_LIMIT = 100_000

    OPEN_LIBRARY_BASE_URL = os.getenv(
        "OPEN_LIBRARY_BASE_URL", "https://openlibrary.org"
    )
    OPEN_LIBRARY_COVERS_URL = os.getenv(
        "OPEN_LIBRARY_COVERS_URL", "https://covers.openlibrary.org"
    )

    OPEN_LIBRARY_USER_AGENT = os.getenv("OPEN_LIBRARY_USER_AGENT", "CineNexus/1.0")
    OPEN_LIBRARY_REQUESTS_PER_SECOND = _read_number(
        "OPEN_LIBRARY_REQUESTS_PER_SECOND", 1.0
    )
    OPEN_LIBRARY_SEARCH_LIMIT = _read_number("OPEN_LIBRARY_SEARCH_LIMIT", 20)
    OPEN_LIBRARY_MAX_PAGES = _read_number("OPEN_LIBRARY_MAX_PAGES", 5)
    OPEN_LIBRARY_MAX_EDITIONS = _read_number("OPEN_LIBRARY_MAX_EDITIONS", 20)
    OPEN_LIBRARY_MAX_AUTHORS = _read_number("OPEN_LIBRARY_MAX_AUTHORS", 5)
    OPEN_LIBRARY_MAX_AUTHOR_WORKS = _read_number(
        "OPEN_LIBRARY_MAX_AUTHOR_WORKS", 20
    )
    OPEN_LIBRARY_DEFAULT_EXTRACTION_PROFILE = os.getenv(
        "OPEN_LIBRARY_DEFAULT_EXTRACTION_PROFILE", "standard"
    ).strip().lower()
    OPEN_LIBRARY_MAX_HTTP_ATTEMPTS_PER_RUN = _read_number(
        "OPEN_LIBRARY_MAX_HTTP_ATTEMPTS_PER_RUN", 100
    )
    OPEN_LIBRARY_LIVE_TEST_ENABLED = _read_bool(
        "OPEN_LIBRARY_LIVE_TEST_ENABLED", False
    )
    OPEN_LIBRARY_LIVE_TEST_MAX_REQUESTS = _read_number(
        "OPEN_LIBRARY_LIVE_TEST_MAX_REQUESTS", 15
    )

    GOOGLE_BOOKS_REQUESTS_PER_SECOND = _read_number(
        "GOOGLE_BOOKS_REQUESTS_PER_SECOND", 2.0
    )
    GOOGLE_BOOKS_SEARCH_LIMIT = _read_number(
        "GOOGLE_BOOKS_SEARCH_LIMIT", 20
    )
    GOOGLE_BOOKS_MAX_PAGES = _read_number(
        "GOOGLE_BOOKS_MAX_PAGES", 5
    )
    GOOGLE_BOOKS_DEFAULT_EXTRACTION_PROFILE = os.getenv(
        "GOOGLE_BOOKS_DEFAULT_EXTRACTION_PROFILE", "standard"
    )
    GOOGLE_BOOKS_DEFAULT_PRINT_TYPE = os.getenv(
        "GOOGLE_BOOKS_DEFAULT_PRINT_TYPE", "books"
    )
    GOOGLE_BOOKS_DEFAULT_ORDER_BY = os.getenv(
        "GOOGLE_BOOKS_DEFAULT_ORDER_BY", "relevance"
    )
    GOOGLE_BOOKS_MAX_ISBN_CANDIDATES = _read_number(
        "GOOGLE_BOOKS_MAX_ISBN_CANDIDATES", 5
    )
    GOOGLE_BOOKS_MAX_HTTP_ATTEMPTS_PER_RUN = _read_number(
        "GOOGLE_BOOKS_MAX_HTTP_ATTEMPTS_PER_RUN", 100
    )
    GOOGLE_BOOKS_LIVE_TEST_ENABLED = _read_bool(
        "GOOGLE_BOOKS_LIVE_TEST_ENABLED", False
    )
    GOOGLE_BOOKS_LIVE_TEST_MAX_REQUESTS = _read_number(
        "GOOGLE_BOOKS_LIVE_TEST_MAX_REQUESTS", 15
    )
    GOOGLE_BOOKS_API_KEY = os.getenv("GOOGLE_BOOKS_API_KEY", "")
    GOOGLE_BOOKS_BASE_URL = os.getenv(
        "GOOGLE_BOOKS_BASE_URL", "https://www.googleapis.com/books/v1"
    )

    SPOTIFY_MAX_HTTP_ATTEMPTS = _read_number("SPOTIFY_MAX_HTTP_ATTEMPTS", 40)
    SPOTIFY_LIVE_TEST_ENABLED = _read_bool("SPOTIFY_LIVE_TEST_ENABLED", False)
    SPOTIFY_LIVE_TEST_MAX_REQUESTS = _read_number("SPOTIFY_LIVE_TEST_MAX_REQUESTS", 15)

    @classmethod
    def validate_spotify(cls) -> None:
        """Require application credentials only for Spotify."""
        if (cls.SPOTIFY_BASE_URL != "https://api.spotify.com/v1"
                or cls.SPOTIFY_TOKEN_URL != "https://accounts.spotify.com/api/token"
                or type(cls.SPOTIFY_LIVE_TEST_ENABLED) is not bool):
            raise ConfigurationError("Invalid Spotify configuration.")
        for value in (cls.SPOTIFY_CLIENT_ID, cls.SPOTIFY_CLIENT_SECRET):
            if not isinstance(value, str) or not value.isascii() or not value.isalnum():
                raise ConfigurationError("Missing or invalid Spotify credentials.")
        for value, cap in ((cls.SPOTIFY_MAX_HTTP_ATTEMPTS, 500),
                           (cls.SPOTIFY_LIVE_TEST_MAX_REQUESTS, 15)):
            if type(value) is not int or not 1 <= value <= cap:
                raise ConfigurationError("Invalid Spotify request limit.")

    SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "")
    SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET", "")
    SPOTIFY_BASE_URL = os.getenv(
        "SPOTIFY_BASE_URL", "https://api.spotify.com/v1"
    )
    SPOTIFY_TOKEN_URL = os.getenv(
        "SPOTIFY_TOKEN_URL", "https://accounts.spotify.com/api/token"
    )

    WIKIDATA_USER_AGENT = os.getenv(
        "WIKIDATA_USER_AGENT", "CineNexus/1.0"
    )
    WIKIDATA_REQUESTS_PER_SECOND = _read_number(
        "WIKIDATA_REQUESTS_PER_SECOND", 1.0
    )
    WIKIDATA_DEFAULT_LANGUAGES = os.getenv(
        "WIKIDATA_DEFAULT_LANGUAGES", "tr,en"
    )
    WIKIDATA_DEFAULT_EXTRACTION_PROFILE = os.getenv(
        "WIKIDATA_DEFAULT_EXTRACTION_PROFILE", "standard"
    )
    WIKIDATA_BATCH_SIZE = _read_number(
        "WIKIDATA_BATCH_SIZE", 10
    )
    WIKIDATA_MAX_RESULTS = _read_number(
        "WIKIDATA_MAX_RESULTS", 50
    )
    WIKIDATA_MAX_HTTP_ATTEMPTS_PER_RUN = _read_number(
        "WIKIDATA_MAX_HTTP_ATTEMPTS_PER_RUN", 50
    )
    WIKIDATA_LIVE_TEST_ENABLED = _read_bool(
        "WIKIDATA_LIVE_TEST_ENABLED", False
    )
    WIKIDATA_LIVE_TEST_MAX_REQUESTS = _read_number(
        "WIKIDATA_LIVE_TEST_MAX_REQUESTS", 10
    )
    WIKIDATA_BASE_URL = os.getenv(
        "WIKIDATA_BASE_URL", "https://www.wikidata.org"
    )
    WIKIDATA_SPARQL_URL = os.getenv(
        "WIKIDATA_SPARQL_URL", "https://query.wikidata.org/sparql"
    )

    MUSICBRAINZ_LIVE_TEST_ENABLED = _read_bool("MUSICBRAINZ_LIVE_TEST_ENABLED", False)
    MUSICBRAINZ_MAX_HTTP_ATTEMPTS = _read_number("MUSICBRAINZ_MAX_HTTP_ATTEMPTS", 30)
    MUSICBRAINZ_BASE_URL = os.getenv(
        "MUSICBRAINZ_BASE_URL", "https://musicbrainz.org/ws/2"
    )
    MUSICBRAINZ_USER_AGENT = os.getenv(
        "MUSICBRAINZ_USER_AGENT", "CineNexus/1.0"
    )

    REQUEST_TIMEOUT = _read_number("REQUEST_TIMEOUT", 30)
    MAX_RETRIES = _read_number("MAX_RETRIES", 3)
    RETRY_DELAY = _read_number("RETRY_DELAY", 2.0)
    MAX_RETRY_DELAY = _read_number("MAX_RETRY_DELAY", 60.0)
    RETRY_JITTER = _read_bool("RETRY_JITTER", True)
    RETRY_JITTER_MAX = _read_number("RETRY_JITTER_MAX", 1.0)

    ETL_BATCH_SIZE = _read_number("ETL_BATCH_SIZE", 500)
    ETL_INITIAL_MOVIE_LIMIT = _read_number("ETL_INITIAL_MOVIE_LIMIT", 100)
    IMDB_MIN_VOTES = _read_number("IMDB_MIN_VOTES", 1000)

    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").strip().upper()
    LOG_DIR = BASE_DIR / "logs"
    LOG_FILE = LOG_DIR / "cinenexus.log"
    LOG_MAX_BYTES = _read_number("LOG_MAX_BYTES", 5_242_880)
    LOG_BACKUP_COUNT = _read_number("LOG_BACKUP_COUNT", 5)
    LOG_TO_CONSOLE = _read_bool("LOG_TO_CONSOLE", True)
    LOG_TO_FILE = _read_bool("LOG_TO_FILE", True)

    @classmethod
    def validate_imdb(cls) -> None:
        """Validate local processing settings without opening the archive."""
        for name, upper_limit in (
            ("IMDB_CHUNK_SIZE", cls.IMDB_MAX_CHUNK_SIZE),
            ("IMDB_TOP_RATED_LIMIT", cls.IMDB_MAX_RESULT_LIMIT),
            ("IMDB_MAX_LOOKUP_IDS", cls.IMDB_MAX_RESULT_LIMIT),
            ("IMDB_VALIDATION_SAMPLE_SIZE", cls.IMDB_MAX_RESULT_LIMIT),
        ):
            value = getattr(cls, name)
            if type(value) is not int or not 1 <= value <= upper_limit:
                raise ConfigurationError(
                    f"{name} must be between 1 and {upper_limit}."
                )
        if type(cls.IMDB_MIN_VOTES) is not int or cls.IMDB_MIN_VOTES < 0:
            raise ConfigurationError("IMDB_MIN_VOTES must be at least 0.")
        if not cls.IMDB_TITLE_TYPES or any(
            not isinstance(item, str)
            or not item.isascii()
            or not item.isalpha()
            for item in cls.IMDB_TITLE_TYPES
        ):
            raise ConfigurationError(
                "IMDB_TITLE_TYPES must contain comma-separated title types."
            )
        for name in ("IMDB_INCLUDE_ADULT", "IMDB_LOCAL_TEST_ENABLED"):
            if type(getattr(cls, name)) is not bool:
                raise ConfigurationError(f"{name} must be a boolean.")

    @classmethod
    def validate_tmdb(cls) -> None:
        """Validate TMDb extraction settings independently of other sources."""
        rate = cls.TMDB_REQUESTS_PER_SECOND
        if not isfinite(rate) or rate <= 0 or not isfinite(1 / rate):
            raise ConfigurationError(
                "TMDB_REQUESTS_PER_SECOND must be a positive finite rate."
            )
        if not 1 <= cls.TMDB_MAX_PAGES <= cls.TMDB_API_PAGE_LIMIT:
            raise ConfigurationError(
                "TMDB_MAX_PAGES must be between 1 and 500."
            )
        if cls.TMDB_LIVE_TEST_MAX_REQUESTS < 1:
            raise ConfigurationError(
                "TMDB_LIVE_TEST_MAX_REQUESTS must be positive."
            )
        if cls.TMDB_DEFAULT_EXTRACTION_PROFILE not in {
            "basic",
            "standard",
            "full"
        }:
            raise ConfigurationError(
                "TMDB_DEFAULT_EXTRACTION_PROFILE must be "
                "basic, standard, or full."
            )

    @classmethod
    def validate_wikidata(cls) -> None:
        """Validate only public WDQS settings."""
        import re

        if (cls.WIKIDATA_BASE_URL != "https://www.wikidata.org"
                or cls.WIKIDATA_SPARQL_URL != "https://query.wikidata.org/sparql"):
            raise ConfigurationError("Invalid Wikidata endpoint.")
        agent = cls.WIKIDATA_USER_AGENT
        if (not isinstance(agent, str) or not agent.isascii()
                or not agent.isprintable() or not agent.strip() or len(agent) > 256):
            raise ConfigurationError("Invalid Wikidata User-Agent.")
        langs = cls.WIKIDATA_DEFAULT_LANGUAGES
        if not isinstance(langs, str) or not re.fullmatch(
            r"[a-z]{2,3}(?:,[a-z]{2,3}){0,4}", langs
        ):
            raise ConfigurationError("Invalid Wikidata languages.")
        rate = cls.WIKIDATA_REQUESTS_PER_SECOND
        if type(rate) not in (int, float) or not 0.01 <= rate <= 1:
            raise ConfigurationError("Invalid Wikidata rate.")
        for key, maximum in (("BATCH_SIZE", 20), ("MAX_RESULTS", 200),
                             ("MAX_HTTP_ATTEMPTS_PER_RUN", 500),
                             ("LIVE_TEST_MAX_REQUESTS", 10)):
            value = getattr(cls, "WIKIDATA_" + key)
            if type(value) is not int or not 1 <= value <= maximum:
                raise ConfigurationError(f"Invalid WIKIDATA_{key}.")
        if cls.WIKIDATA_DEFAULT_EXTRACTION_PROFILE not in ("basic", "standard", "full"):
            raise ConfigurationError("Invalid Wikidata profile.")
        if type(cls.WIKIDATA_LIVE_TEST_ENABLED) is not bool:
            raise ConfigurationError("Invalid Wikidata live flag.")

    @classmethod
    def validate_google_books(cls) -> None:
        """Validate local limits independently of other services."""
        rate = cls.GOOGLE_BOOKS_REQUESTS_PER_SECOND
        if type(rate) not in (int, float) or not 0.01 <= rate <= 2:
            raise ConfigurationError("Invalid Google Books request rate.")
        for suffix, maximum in (
            ("SEARCH_LIMIT", 40), ("MAX_PAGES", 20),
            ("MAX_ISBN_CANDIDATES", 40), ("MAX_HTTP_ATTEMPTS_PER_RUN", 1000),
            ("LIVE_TEST_MAX_REQUESTS", 15),
        ):
            value = getattr(cls, "GOOGLE_BOOKS_" + suffix)
            if type(value) is not int or not 1 <= value <= maximum:
                raise ConfigurationError(f"Invalid GOOGLE_BOOKS_{suffix}.")
        if type(cls.GOOGLE_BOOKS_LIVE_TEST_ENABLED) is not bool:
            raise ConfigurationError("Invalid Google Books live flag.")
        if cls.GOOGLE_BOOKS_DEFAULT_EXTRACTION_PROFILE not in (
            "basic", "standard", "full"
        ):
            raise ConfigurationError("Invalid Google Books default profile.")
        if cls.GOOGLE_BOOKS_DEFAULT_PRINT_TYPE not in ("all", "books", "magazines"):
            raise ConfigurationError("Invalid Google Books print type.")
        if cls.GOOGLE_BOOKS_DEFAULT_ORDER_BY not in ("newest", "relevance"):
            raise ConfigurationError("Invalid Google Books order.")

    @classmethod
    def validate_open_library(cls) -> None:
        """Validate Open Library settings without requiring other API keys."""
        rate = cls.OPEN_LIBRARY_REQUESTS_PER_SECOND
        if type(rate) not in {int, float} or not 0.01 <= rate <= 1:
            raise ConfigurationError(
                "OPEN_LIBRARY_REQUESTS_PER_SECOND must be between 0.01 and 1."
            )
        for name, maximum in (
            ("OPEN_LIBRARY_SEARCH_LIMIT", 100),
            ("OPEN_LIBRARY_MAX_PAGES", 20),
            ("OPEN_LIBRARY_MAX_EDITIONS", 100),
            ("OPEN_LIBRARY_MAX_AUTHORS", 20),
            ("OPEN_LIBRARY_MAX_AUTHOR_WORKS", 100),
            ("OPEN_LIBRARY_MAX_HTTP_ATTEMPTS_PER_RUN", 1000),
            ("OPEN_LIBRARY_LIVE_TEST_MAX_REQUESTS", 15),
        ):
            value = getattr(cls, name)
            if type(value) is not int or not 1 <= value <= maximum:
                raise ConfigurationError(f"{name} must be between 1 and {maximum}.")
        agent = cls.OPEN_LIBRARY_USER_AGENT
        if (
            not isinstance(agent, str)
            or not 1 <= len(agent) <= 256
            or not agent.strip()
            or any(not 32 <= ord(char) <= 126 for char in agent)
        ):
            raise ConfigurationError("OPEN_LIBRARY_USER_AGENT must be printable ASCII.")
        if cls.OPEN_LIBRARY_DEFAULT_EXTRACTION_PROFILE not in (
            "basic", "standard", "full"
        ):
            raise ConfigurationError("Invalid Open Library default profile.")
        if type(cls.OPEN_LIBRARY_LIVE_TEST_ENABLED) is not bool:
            raise ConfigurationError("OPEN_LIBRARY_LIVE_TEST_ENABLED must be a boolean.")

    @classmethod
    def validate_logging(cls) -> None:
        """Validate the ETL logging settings without opening handlers."""
        levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if cls.LOG_LEVEL not in levels:
            raise ConfigurationError("LOG_LEVEL must be a standard ETL level.")
        if cls.LOG_MAX_BYTES <= 0:
            raise ConfigurationError("LOG_MAX_BYTES must be greater than 0.")
        if cls.LOG_BACKUP_COUNT < 0:
            raise ConfigurationError("LOG_BACKUP_COUNT must be at least 0.")

    @classmethod
    def validate(cls) -> list[str]:
        """Return missing setting names and reject invalid numeric ranges."""
        if cls.REQUEST_TIMEOUT <= 0:
            raise ConfigurationError("REQUEST_TIMEOUT must be greater than 0.")
        if cls.MAX_RETRIES < 0:
            raise ConfigurationError("MAX_RETRIES must be at least 0.")
        if not isfinite(cls.RETRY_DELAY) or cls.RETRY_DELAY < 0:
            raise ConfigurationError(
                "RETRY_DELAY must be finite and greater than or equal to 0."
            )
        if not isfinite(cls.MAX_RETRY_DELAY) or cls.MAX_RETRY_DELAY <= 0:
            raise ConfigurationError(
                "MAX_RETRY_DELAY must be positive and finite."
            )
        if not isfinite(cls.RETRY_JITTER_MAX) or cls.RETRY_JITTER_MAX < 0:
            raise ConfigurationError(
                "RETRY_JITTER_MAX must be finite and at least 0."
            )
        if cls.ETL_BATCH_SIZE <= 0:
            raise ConfigurationError("ETL_BATCH_SIZE must be greater than 0.")
        if cls.ETL_INITIAL_MOVIE_LIMIT <= 0:
            raise ConfigurationError(
                "ETL_INITIAL_MOVIE_LIMIT must be greater than 0."
            )
        cls.validate_logging()
        cls.validate_tmdb()
        cls.validate_imdb()
        cls.validate_open_library()
        cls.validate_google_books()
        cls.validate_wikidata()

        required_settings = (
            "TMDB_ACCESS_TOKEN",
            "GOOGLE_BOOKS_API_KEY",
            "SPOTIFY_CLIENT_ID",
            "SPOTIFY_CLIENT_SECRET",
            "MONGO_URI",
            "MONGO_DB_NAME",
        )
        return [
            name
            for name in required_settings
            if not getattr(cls, name).strip()
        ]
