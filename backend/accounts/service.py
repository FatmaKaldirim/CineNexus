"""Membership operations. The catalogue database only exposes public documents elsewhere."""

from datetime import UTC, datetime
from typing import Protocol

from fastapi import HTTPException
from pydantic import SecretStr
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from backend.accounts.models import Login, Profile, Registration


class Passwords(Protocol):
    """The account service never has a plaintext fallback."""

    def digest(self, password: SecretStr) -> str: ...

    def matches(self, password: SecretStr, encoded: str | None) -> bool: ...


def register(db: Database, data: Registration, passwords: Passwords) -> Profile:
    """Let the unique indexes settle simultaneous registration attempts."""
    now = datetime.now(UTC)
    row = {
        "username": data.username, "email": data.email,
        "password_hash": passwords.digest(data.password),
        "role": "user", "is_active": True, "is_verified": False,
        "preferred_language": "tr", "preferred_region": "TR",
        "created_at": now, "updated_at": now,
    }
    try:
        db["users"].insert_one(row)
    except DuplicateKeyError:
        raise HTTPException(409) from None
    return Profile.model_validate(row)

def authenticate(db: Database, data: Login, passwords: Passwords) -> dict:
    """Give the same failure for unknown, disabled and incorrectly authenticated accounts."""
    field = "email" if "@" in data.identifier else "username"
    row = db["users"].find_one({field: data.identifier})
    matched = passwords.matches(data.password, row.get("password_hash") if row else None)
    if not matched or not row or not row.get("is_active"):
        raise HTTPException(401)
    row.pop("password_hash", None)
    return row
