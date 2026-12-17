"""Argon2id verification with bounded memory concurrency and a dummy account path."""

from secrets import token_urlsafe
from threading import BoundedSemaphore

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException
from pydantic import SecretStr


class ArgonPasswords:
    """Use a separate random salt for each account and do comparable work on a miss."""

    def __init__(self) -> None:
        self._hasher = PasswordHasher(type=Type.ID, memory_cost=65536, time_cost=3,
                                      parallelism=2)
        self._capacity = BoundedSemaphore(2)
        self._dummy = self._hasher.hash(token_urlsafe(32))

    def digest(self, password: SecretStr) -> str:
        if not self._capacity.acquire(timeout=1):
            raise HTTPException(429, headers={"Retry-After": "2"})
        try:
            return self._hasher.hash(password.get_secret_value())
        finally:
            self._capacity.release()

    def matches(self, password: SecretStr, encoded: str | None) -> bool:
        if not self._capacity.acquire(timeout=1):
            raise HTTPException(429, headers={"Retry-After": "2"})
        try:
            valid = self._hasher.verify(encoded or self._dummy, password.get_secret_value())
            return bool(encoded and valid)
        except (VerificationError, InvalidHashError):
            return False
        finally:
            self._capacity.release()
