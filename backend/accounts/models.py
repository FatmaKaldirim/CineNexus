"""Account inputs are closed. Responses only expose fields for the signed-in owner."""

from datetime import datetime
from typing import Annotated
from unicodedata import normalize

from email_validator import EmailNotValidError, validate_email
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from backend.accounts.schema import USERNAME


def login_key(value: str) -> str:
    """Normalize Turkish dotted I consistently for login and uniqueness."""
    return normalize("NFC", value.strip()).replace("İ", "i").lower()


class AccountInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Registration(AccountInput):
    username: str = Field(pattern=USERNAME)
    email: str = Field(max_length=254)
    password: Annotated[SecretStr, Field(min_length=15, max_length=128)]

    @field_validator("username", mode="before")
    @classmethod
    def canonical_username(cls, value: object) -> object:
        return login_key(value) if isinstance(value, str) else value

    @field_validator("email")
    @classmethod
    def canonical_email(cls, value: str) -> str:
        try:
            return validate_email(login_key(value), check_deliverability=False).normalized
        except EmailNotValidError:
            raise ValueError("Invalid email.") from None

    @field_validator("password")
    @classmethod
    def valid_password(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("Empty password.")
        return value


class Profile(BaseModel):
    """Private fields for the owner. No password, hash or session identifier."""

    username: str
    email: str
    display_name: str = ""
    bio: str = ""
    preferred_language: str = "tr"
    preferred_region: str = "TR"
    role: str
    is_verified: bool
    created_at: datetime
    last_login_at: datetime | None = None

class Login(AccountInput):
    identifier: str = Field(min_length=1, max_length=254)
    password: Annotated[SecretStr, Field(min_length=1, max_length=128)]

    @field_validator("identifier")
    @classmethod
    def canonical_identifier(cls, value: str) -> str:
        return login_key(value)

class Session(BaseModel):
    user: Profile
    expires_at: datetime

class ProfileChanges(AccountInput):
    """Only these four fields can be patched, and omissions are never overwritten."""

    display_name: str = Field(default="", max_length=60, pattern=r"^[^\x00-\x1f\x7f]*$")
    bio: str = Field(default="", max_length=300)
    preferred_language: str = Field(default="tr", pattern="^[a-z]{2}$")
    preferred_region: str = Field(default="TR", pattern="^[A-Z]{2}$")

    @field_validator("display_name", "bio")
    @classmethod
    def clean_text(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Unexpected character.")
        return value.strip()

    @model_validator(mode="after")
    def require_update(self) -> "ProfileChanges":
        if not self.model_fields_set:
            raise ValueError("No changes.")
        return self

class MembershipSummary(BaseModel):
    total: int
    active: int
