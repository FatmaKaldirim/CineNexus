"""Short-lived signed sessions. JWTs contain only opaque identifiers and time limits."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_bytes, token_hex

import jwt
from bson import ObjectId

from etl.config import Config
from etl.utils.exceptions import ConfigurationError

ISSUER = "cinenexus.local"
AUDIENCE = "cinenexus.web"
ALGORITHM = "HS256"
COOKIE = "cinenexus_session"
COOKIE_PATH = "/api/v1/"


@dataclass(frozen=True)
class Ticket:
    """The database sees a digest of the session nonce, never the cookie."""

    user_id: ObjectId
    digest: str
    expires_at: datetime


class Tokens:
    def __init__(self, key: bytes, minutes: int):
        if len(key) < 32 or not 1 <= minutes <= 1440:
            raise ConfigurationError("Invalid membership signing configuration.")
        self._key = key
        self.lifetime = minutes * 60

    @classmethod
    def configured(cls) -> "Tokens":
        """A fresh local checkout without a signing key gets process-only sessions."""
        if Config.JWT_ALGORITHM != ALGORITHM:
            raise ConfigurationError("Unsupported session algorithm.")
        key = Config.JWT_SECRET_KEY.encode("utf8") or token_bytes(48)
        return cls(key, Config.ACCESS_TOKEN_EXPIRE_MINUTES)

    def issue(self, user_id: ObjectId, now: datetime) -> tuple[str, Ticket]:
        issued = now.astimezone(UTC).replace(microsecond=0)
        expires = issued + timedelta(seconds=self.lifetime)
        nonce = token_hex(32)
        payload = {"sub": str(user_id), "iat": issued, "exp": expires, "jti": nonce,
                   "iss": ISSUER, "aud": AUDIENCE}
        signed = jwt.encode(payload, self._key, algorithm=ALGORITHM)
        return signed, Ticket(user_id, sha256(nonce.encode()).hexdigest(), expires)

    def read(self, token: str | None) -> Ticket | None:
        """Reject malformed tokens and never accept an algorithm selected by a client."""
        if not token or len(token) > 2048:
            return None
        try:
            payload = jwt.decode(
                token, self._key, algorithms=[ALGORITHM], issuer=ISSUER, audience=AUDIENCE,
                options={"require": ["sub", "jti", "iat", "exp", "iss", "aud"],
                         "strict_aud": True},
            )
            start, end = payload["iat"], payload["exp"]
            if (type(start) is not int or type(end) is not int
                    or not 0 < end - start <= self.lifetime
                    or not ObjectId.is_valid(payload["sub"])
                    or not re.fullmatch("[0-9a-f]{64}", payload["jti"])):
                return None
            digest = sha256(payload["jti"].encode()).hexdigest()
            return Ticket(ObjectId(payload["sub"]), digest, datetime.fromtimestamp(end, UTC))
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError, OSError):
            return None
