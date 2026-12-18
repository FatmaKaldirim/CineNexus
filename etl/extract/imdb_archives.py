"""Opt-in, non-overwriting download of official personal-use IMDb archives."""

import gzip
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from requests import RequestException

from etl.clients.base_client import BaseClient
from etl.config import Config
from etl.extract.imdb_catalogue import HEADERS
from etl.utils.exceptions import ConfigurationError, DataValidationError, ExtractionError
from etl.utils.file_utils import RawJSONStore
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy

MAX_BYTES = 2_000_000_000


def _download(client: BaseClient, key: str, path: Path) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        part = Path(temp.name)
    try:
        with client.request("GET", key + ".tsv.gz", stream=True, timeout=(10, 60)) as response:
            length = int(response.headers.get("Content-Length", 0))
            if response.status_code != 200 or length > MAX_BYTES:
                raise DataValidationError("Unexpected IMDb archive response.")
            with part.open("wb") as stream:
                for chunk in response.iter_content(512 * 1024):
                    if stream.tell() + len(chunk) > MAX_BYTES:
                        raise DataValidationError("Archive exceeds size budget.")
                    stream.write(chunk)
                if length and stream.tell() != length:
                    raise DataValidationError("Incomplete archive.")
        with gzip.open(part) as archive:
            if archive.readline(1024).decode().rstrip().split("\t") != HEADERS[key].split():
                raise DataValidationError("Unexpected IMDb archive header.")
            total = 0
            while chunk := archive.read(1024 * 1024):
                total += len(chunk)
                if total > 20 * MAX_BYTES:
                    raise DataValidationError("Unexpected expanded size.")
            if not total:
                raise DataValidationError("Empty archive.")
        # Atomic, fails if a file appeared while we were downloading.
        os.link(part, path)
    except RequestException:
        raise ExtractionError("IMDb archive transfer failed.") from None
    finally:
        part.unlink(missing_ok=True)


def fetch_missing(attempts: dict) -> dict:
    """Existing archives are local inputs and never silently replaced."""
    if Config.IMDB_DATASET_URL != "https://datasets.imdbws.com":
        raise ConfigurationError("Unexpected IMDb host.")
    store = RawJSONStore(Config.RAW_DATA_DIR)
    store.create_directory("imdb")
    attempts["imdb"] = 0
    with BaseClient(Config.IMDB_DATASET_URL, source_name="IMDb",
                    headers={"Accept": "*/*", "Accept-Encoding": "identity"},
                    rate_limiter=RateLimiter(requests_per_second=1),
                    retry_policy=RetryPolicy(max_retries=0)) as client:
        for key in HEADERS:
            path = store.resolve_path("imdb/" + key + ".tsv.gz")
            if path.is_file():
                continue
            attempts["imdb"] += 1
            _download(client, key, path)
    return dict(downloaded=attempts["imdb"])
