"""Idempotent membership setup, kept separate from the public ETL collections."""

from pymongo.database import Database
from pymongo.errors import CollectionInvalid

from etl.load.mongodb_connection import database
from etl.utils.exceptions import DatabaseError

USERNAME = r"^[a-z0-9çğıöşü][a-z0-9çğıöşü_]{2,29}$"
ROLES = ("user", "moderator", "admin")


def user_validator() -> dict:
    """Define allowed account properties. Credentials can only be stored as hashes."""
    return {"$jsonSchema": {
        "bsonType": "object",
        "additionalProperties": False,
        "required": [
            "_id", "username", "email", "password_hash", "role", "is_active",
            "is_verified", "created_at", "updated_at",
        ],
        "properties": {
            "_id": {"bsonType": "objectId"},
            "username": {"bsonType": "string", "pattern": USERNAME},
            "email": {"bsonType": "string", "maxLength": 254, "pattern": r"^[^@\s]+@[^@\s]+$"},
            "password_hash": {"bsonType": "string", "pattern": r"^\$argon2id\$v=19\$",
                              "maxLength": 512},
            "display_name": {"bsonType": "string", "maxLength": 60},
            "bio": {"bsonType": "string", "maxLength": 300},
            "preferred_language": {"bsonType": "string", "pattern": "^[a-z]{2}$"},
            "preferred_region": {"bsonType": "string", "pattern": "^[A-Z]{2}$"},
            "role": {"enum": list(ROLES)},
            "is_active": {"bsonType": "bool"},
            "is_verified": {"bsonType": "bool"},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
            "last_login_at": {"bsonType": "date"},
        },
    }}


def checked_collection(db: Database, name: str, validator: dict) -> None:
    """Create once or check the existing definition without modifying any records."""
    if name not in db.list_collection_names():
        try:
            db.create_collection(name, validator=validator, validationLevel="strict",
                                 validationAction="error")
        except CollectionInvalid:
            # Another worker may already have created the collection.
            pass
    options = db[name].options()
    if (options.get("validator") != validator
            or options.get("validationLevel", "strict") != "strict"
            or options.get("validationAction", "error") != "error"):
        raise DatabaseError("Account schema mismatch. Existing data was not modified.")


def ensure_accounts(db: Database) -> None:
    """Enforce unique canonical login identifiers even under concurrent registration."""
    checked_collection(db, "users", user_validator())
    for field in ("username", "email"):
        db["users"].create_index(field, name="uniq_" + field, unique=True)


def ensure_sessions(db: Database) -> None:
    """Store only the digest, owner and expiration of each signed token."""
    rule = {"$jsonSchema": {
        "bsonType": "object", "additionalProperties": False,
        "required": ["_id", "user_id", "expires_at"],
        "properties": {
            "_id": {"bsonType": "string", "pattern": "^[a-f0-9]{64}$"},
            "user_id": {"bsonType": "objectId"},
            "expires_at": {"bsonType": "date"},
        },
    }}
    checked_collection(db, "user_sessions", rule)
    db["user_sessions"].create_index("expires_at", name="session_expiry", expireAfterSeconds=0)
    db["user_sessions"].create_index("user_id", name="session_owner")


def prepare(db: Database) -> None:
    ensure_accounts(db)
    ensure_sessions(db)


if __name__ == "__main__":
    with database() as local:
        prepare(local)
        print("Membership schema and indexes verified.")
