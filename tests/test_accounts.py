"""Offline membership contract tests. No external services or real accounts."""

from unittest.mock import MagicMock, call

import pytest

from backend.accounts.schema import ensure_accounts, user_validator
from etl.utils.exceptions import DatabaseError


def test_accounts_schema_closed_and_indexed():
    mock = MagicMock()
    schema = user_validator()
    mock.__getitem__.return_value.options.return_value = {"validator": schema}
    ensure_accounts(mock)
    contract = schema["$jsonSchema"]
    assert not contract["additionalProperties"]
    assert "password" not in contract["properties"]
    assert "argon2id" in contract["properties"]["password_hash"]["pattern"]
    assert mock["users"].create_index.call_args_list == [
        call("username", name="uniq_username", unique=True),
        call("email", name="uniq_email", unique=True),
    ]


def test_existing_unknown_accounts_are_never_replaced():
    mock = MagicMock()
    mock.list_collection_names.return_value = ["users"]
    mock["users"].options.return_value = {}
    with pytest.raises(DatabaseError):
        ensure_accounts(mock)
    mock.create_collection.assert_not_called()
    mock.drop_collection.assert_not_called()
    mock["users"].create_index.assert_not_called()

def test_registration_rejects_unknown_privileges():
    from pydantic import ValidationError

    from backend.accounts.models import Registration

    for name in ("role", "is_active", "is_verified", "password_hash"):
        with pytest.raises(ValidationError):
            Registration(**signup_data(), **{name: "admin"})


def signup_data():
    return {"username": "  Örnek_1 ", "email": "Test@Example.org",
            "password": "synthetic-" + "x" * 12}


@pytest.mark.parametrize("change", [
    {"username": "a"}, {"username": "bad username"}, {"email": "x@"},
    {"password": "x" * 14}, {"password": "x" * 129}, {"password": " " * 20},
])
def test_registration_rejects_invalid_input(change):
    from pydantic import ValidationError

    from backend.accounts.models import Registration

    with pytest.raises(ValidationError):
        Registration(**(signup_data() | change))


def test_registration_only_writes_digest_and_standard_role():
    from backend.accounts.models import Registration
    from backend.accounts.service import register

    db, passwords = MagicMock(), MagicMock()
    passwords.digest.return_value = "sentinel"
    profile = register(db, Registration(**signup_data()), passwords)
    record = db["users"].insert_one.call_args.args[0]
    assert record["password_hash"] == "sentinel" and "password" not in record
    assert record["username"] == "örnek_1" and record["email"] == "test@example.org"
    assert profile.role == "user" and not profile.is_verified
    assert "password" not in profile.model_dump_json()


def test_unique_violation_hides_duplicate_key():
    from fastapi import HTTPException
    from pymongo.errors import DuplicateKeyError

    from backend.accounts.models import Registration
    from backend.accounts.service import register

    db = MagicMock()
    db["users"].insert_one.side_effect = DuplicateKeyError("private")
    with pytest.raises(HTTPException) as error:
        register(db, Registration(**signup_data()), MagicMock())
    assert error.value.status_code == 409 and "private" not in str(error.value)

@pytest.mark.parametrize(("identifier", "field", "value"), [
    (" Örnek_1 ", "username", "örnek_1"), ("Test@Example.org", "email", "test@example.org"),
])
def test_login_uses_one_exact_identifier(identifier, field, value):
    from backend.accounts.models import Login
    from backend.accounts.service import authenticate

    db, passwords = MagicMock(), MagicMock()
    db["users"].find_one.return_value = {"password_hash": "sentinel", "is_active": True}
    row = authenticate(db, Login(identifier=identifier, password="value"), passwords)
    db["users"].find_one.assert_called_once_with({field: value})
    assert "password_hash" not in row


@pytest.mark.parametrize(("record", "correct"), [
    (None, False), ({"is_active": False}, True), ({"is_active": True}, False),
])
def test_unknown_inactive_and_wrong_use_same_failure(record, correct):
    from fastapi import HTTPException

    from backend.accounts.models import Login
    from backend.accounts.service import authenticate

    db, passwords = MagicMock(), MagicMock()
    db["users"].find_one.return_value = record
    passwords.matches.return_value = correct
    with pytest.raises(HTTPException) as error:
        authenticate(db, Login(identifier="sample", password="value"), passwords)
    assert error.value.status_code == 401
    passwords.matches.assert_called_once()

@pytest.fixture(scope="module")
def passwords():
    from backend.accounts.passwords import ArgonPasswords

    return ArgonPasswords()


def test_password_salts_and_correct_verification(passwords):
    from pydantic import SecretStr

    original = SecretStr(signup_data()["password"])
    first = passwords.digest(original)
    second = passwords.digest(original)
    assert first.startswith("$argon2id$") and first != second
    assert passwords.matches(original, first)
    assert not passwords.matches(SecretStr("wrong"), second)
    assert not passwords.matches(original, None)
    assert not passwords.matches(original, "invalid")


def test_password_whitespace_and_unicode_preserved(passwords):
    from pydantic import SecretStr

    original = "  çevrimdışı deneme "
    encoded = passwords.digest(SecretStr(original))
    assert passwords.matches(SecretStr(original), encoded)
    assert not passwords.matches(SecretStr(original.strip()), encoded)

def test_signed_token_has_only_opaque_subject_and_expires():
    from datetime import UTC, datetime, timedelta
    from secrets import token_bytes

    from bson import ObjectId

    from backend.accounts.tokens import Tokens

    tokens = Tokens(token_bytes(48), 15)
    now = datetime.now(UTC)
    signed, ticket = tokens.issue(ObjectId(), now)
    assert tokens.read(signed) == ticket
    assert Tokens(token_bytes(48), 15).read(signed) is None
    assert tokens.read(tokens.issue(ticket.user_id, now - timedelta(hours=1))[0]) is None
    assert tokens.read(tokens.issue(ticket.user_id, now + timedelta(hours=1))[0]) is None
    assert tokens.read("invalid") is None
    assert tokens.read(None) is None


@pytest.mark.parametrize("change", [
    {"aud": "other"}, {"iss": "other"}, {"jti": "bad"}, {"sub": "bad"}, {"iat": None},
])
def test_wrong_or_incomplete_signed_claims_are_rejected(change):
    from datetime import UTC, datetime
    from secrets import token_bytes

    import jwt
    from bson import ObjectId

    from backend.accounts.tokens import ALGORITHM, AUDIENCE, Tokens

    key = token_bytes(48)
    tokens = Tokens(key, 15)
    signed, _ = tokens.issue(ObjectId(), datetime.now(UTC))
    payload = jwt.decode(signed, key, algorithms=[ALGORITHM], audience=AUDIENCE)
    assert set(payload) == {"sub", "iat", "exp", "jti", "aud", "iss"}
    assert tokens.read(jwt.encode(payload | change, key, algorithm=ALGORITHM)) is None
    payload.pop("jti")
    assert tokens.read(jwt.encode(payload, key, algorithm=ALGORITHM)) is None


def test_session_configuration_bounds():
    from secrets import token_bytes

    from backend.accounts.tokens import Tokens
    from etl.utils.exceptions import ConfigurationError

    for key, minutes in ((token_bytes(8), 60), (token_bytes(48), 0), (token_bytes(48), 1441)):
        with pytest.raises(ConfigurationError):
            Tokens(key, minutes)

@pytest.mark.parametrize("data", [
    {}, {"role": "admin"}, {"is_verified": True}, {"email": "test@example.org"},
    {"password_hash": "other"}, {"_id": "1"}, {"is_active": False}, {"preferred_region": "123"},
    {"bio": "x" * 301}, {"display_name": None},
])
def test_profile_patch_is_closed(data):
    from pydantic import ValidationError

    from backend.accounts.models import ProfileChanges

    with pytest.raises(ValidationError):
        ProfileChanges(**data)


def test_profile_patch_only_submitted_fields():
    from backend.accounts.models import ProfileChanges

    changes = ProfileChanges(display_name="  Örnek  ")
    assert changes.model_dump(exclude_unset=True) == {"display_name": "Örnek"}

@pytest.fixture
def member_api(passwords):
    from contextlib import nullcontext
    from datetime import UTC, datetime

    from bson import ObjectId
    from fastapi.testclient import TestClient

    from backend.main import create_app

    user = {
        "_id": ObjectId(), "username": "sample", "email": "sample@example.org",
        "role": "user", "is_verified": False, "is_active": True, "created_at": datetime.now(UTC),
    }
    people, sessions = MagicMock(), MagicMock()
    people.find_one.side_effect = lambda *args: dict(user) if user["is_active"] else None
    people.find_one_and_update.side_effect = lambda *args, **kwargs: dict(user)
    sessions.find_one.return_value = {}
    db = {"users": people, "user_sessions": sessions}
    api = create_app(db_provider=lambda: nullcontext(db))
    with TestClient(api, base_url="http://127.0.0.1:8000") as client:
        account_api = next(r.app for r in api.routes if getattr(r, "path", "") == "/api/v1/auth")
        account_api.state.passwords = passwords
        yield client, user, people, sessions, account_api.state.tokens


AUTH = "/api/v1/auth"
WEB = {"X-CineNexus": "web", "Origin": "http://127.0.0.1:5173"}


def enable_session(member_api):
    from datetime import UTC, datetime

    from backend.accounts.tokens import COOKIE, COOKIE_PATH

    client, user, _, sessions, tokens = member_api
    signed, ticket = tokens.issue(user["_id"], datetime.now(UTC))
    sessions.find_one.return_value = {"_id": ticket.digest, "user_id": user["_id"]}
    client.cookies.set(COOKIE, signed, path=COOKIE_PATH)
    return ticket


def test_anonymous_cannot_read_profile_or_admin(member_api):
    client, *_ = member_api
    assert client.get(AUTH + "/session").json() is None
    for path in ("/me", "/admin/summary"):
        assert client.get(AUTH + path).status_code == 401


def test_live_permissions_are_rechecked_and_demotion_is_immediate(member_api):
    client, user, people, _, _ = member_api
    enable_session(member_api)
    path = AUTH + "/admin/summary"
    for role in ("user", "moderator"):
        user["role"] = role
        assert client.get(path).status_code == 403
    people.count_documents.assert_not_called()
    people.count_documents.side_effect = [3, 2]
    user["role"] = "admin"
    assert client.get(path).json() == {"total": 3, "active": 2}
    user["role"] = "user"
    assert client.get(path).status_code == 403
    user["is_active"] = False
    assert client.get(path).status_code == 401


def test_profile_write_targets_authenticated_id_only(member_api):
    client, user, people, _, _ = member_api
    enable_session(member_api)
    assert client.patch(AUTH + "/me", json={"role": "admin"}, headers=WEB).status_code == 422
    people.find_one_and_update.assert_not_called()
    r = client.patch(AUTH + "/me", json={"bio": "Sample"}, headers=WEB)
    assert r.status_code == 200
    where, update = people.find_one_and_update.call_args.args
    assert where == {"_id": user["_id"], "is_active": True}
    assert set(update["$set"]) == {"bio", "updated_at"}
    assert "password_hash" not in r.json() and "_id" not in r.json()

def test_logout_revokes_only_this_session_and_replay_fails(member_api):
    client, user, _, sessions, _ = member_api
    ticket = enable_session(member_api)
    assert client.get(AUTH + "/me").status_code == 200
    assert client.post(AUTH + "/logout", json={}, headers=WEB).status_code == 204
    sessions.delete_one.assert_called_once_with({"_id": ticket.digest, "user_id": user["_id"]})
    sessions.find_one.return_value = None
    assert client.get(AUTH + "/me").status_code == 401
    assert client.post(AUTH + "/logout", json={}, headers=WEB).status_code == 204


def test_http_cookie_round_trip_and_no_store(member_api, passwords):
    from pydantic import SecretStr

    from backend.accounts.tokens import COOKIE

    client, user, people, sessions, _ = member_api
    data = signup_data()
    user["password_hash"] = passwords.digest(SecretStr(data["password"]))
    payload = {"identifier": user["username"], "password": data["password"]}
    login = client.post(AUTH + "/login", json=payload, headers=WEB)
    assert login.status_code == 200
    assert "password" not in login.text and "token" not in login.text
    assert login.headers["cache-control"] == "no-store"
    cookie = next(c for c in client.cookies.jar if c.name == COOKIE)
    assert cookie.has_nonstandard_attr("HttpOnly")
    assert cookie.get_nonstandard_attr("SameSite") == "strict"
    assert cookie.path == "/api/v1/"
    stored = sessions.insert_one.call_args.args[0]
    assert set(stored) == {"_id", "user_id", "expires_at"}
    sessions.find_one.return_value = stored
    assert client.get(AUTH + "/me").status_code == 200
    assert client.post(AUTH + "/logout", json={}, headers=WEB).status_code == 204
    assert not any(c.name == COOKIE for c in client.cookies.jar)
    sessions.find_one.return_value = None
    client.cookies.jar.set_cookie(cookie)
    assert client.get(AUTH + "/me").status_code == 401


@pytest.mark.parametrize("headers", [
    {}, {**WEB, "Origin": "https://example.org"}, {**WEB, "Sec-Fetch-Site": "cross-site"},
    {**WEB, "Content-Type": "text/plain"},
])
def test_unsafe_mutations_rejected(member_api, headers):
    client, _, people, sessions, _ = member_api
    for endpoint in ("/register", "/login", "/logout"):
        response = client.post(AUTH + endpoint, headers=headers, json={})
        assert response.status_code == 403
    sessions.delete_one.assert_not_called()
    people.insert_one.assert_not_called()


def test_invalid_payloads_do_not_echo_input(member_api):
    client, *_ = member_api
    values = signup_data() | {"role": "admin"}
    response = client.post(AUTH + "/register", headers=WEB, json=values)
    assert response.status_code == 422
    assert values["password"] not in response.text and values["email"] not in response.text


def test_rate_budget_recovers_after_window(monkeypatch):
    from fastapi import HTTPException

    from backend.accounts import api

    clock = [0]
    monkeypatch.setattr(api, "monotonic", lambda: clock[0])
    budget = api.LoginBudget()
    for _ in range(12):
        budget.check()
    with pytest.raises(HTTPException) as exc:
        budget.check()
    assert exc.value.status_code == 429 and "Retry-After" in exc.value.headers
    clock[0] = 61
    budget.check()
