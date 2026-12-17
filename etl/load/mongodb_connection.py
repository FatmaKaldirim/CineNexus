"""Short-lived, local-only MongoDB sessions for the CineNexus ETL."""

from collections.abc import Iterator
from contextlib import contextmanager

from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError

from etl.config import Config
from etl.utils.exceptions import ConfigurationError, DatabaseError
from etl.utils.logger import get_logger


def _target() -> str:
    """Reject alternate databases, URI options and remote seeds before connecting."""
    allowed = {f"mongodb://{host}:27017{suffix}" for host in ("localhost", "127.0.0.1")
               for suffix in ("", "/", "/cinenexus")}
    if Config.MONGO_DB_NAME != "cinenexus" or Config.MONGO_URI not in allowed:
        raise ConfigurationError("Expected a local CineNexus MongoDB configuration.")
    return Config.MONGO_URI.replace("localhost", "127.0.0.1")


@contextmanager
def database(*, client: MongoClient | None = None) -> Iterator[Database]:
    """Ping before use. Close only owned clients and keep driver details private."""
    uri = _target()
    owned = client is None
    try:
        if owned:
            client = MongoClient(
                uri, appname="CineNexus-ETL", directConnection=True, tz_aware=True,
                serverSelectionTimeoutMS=4000, connectTimeoutMS=4000, socketTimeoutMS=30000,
                retryWrites=False, w=1,
            )
        db = client[Config.MONGO_DB_NAME]
        if db.command("ping").get("ok") != 1:
            raise DatabaseError("MongoDB ping failed.")
        yield db
    except PyMongoError as exc:
        get_logger(__name__).error("MongoDB operation failed: %s", type(exc).__name__)
        raise DatabaseError("MongoDB operation failed.") from None
    finally:
        if owned and client is not None:
            client.close()
