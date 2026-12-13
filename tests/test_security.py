"""Synthetic redaction cases for text, headers and URL-encoded data."""

import json
from urllib.parse import quote

import pytest

from etl.utils.security import (
    REDACTED,
    redact_text,
    redact_value,
    safe_endpoint,
)


@pytest.mark.parametrize(
    "field",
    [
        "api_key", "ApiKey", "access_token", "refresh_token", "token",
        "AUTHORIzATION", "Proxy-Authorization", "client_secret", "password",
        "password_hash", "secret", "jwt_secret", "JWT_SECRET_KEY", "cookie",
        "Set-Cookie", "key",
    ],
)
def test_sensitive_fields_are_case_insensitive(field: str) -> None:
    secret = "synthetic-credential"
    data = {"container": [{field: secret, "visible": "ok"}]}
    assert redact_value(data) == {
        "container": [{field: REDACTED, "visible": "ok"}],
    }
    assert data["container"][0][field] == secret
    assert secret not in redact_text(json.dumps(data))


@pytest.mark.parametrize(
    "template",
    [
        "Authorization: Bearer {}",
        "Proxy-Authorization: Basic {}",
        "Cookie: session={}; alpha=one",
        "set-cookie: auth={}; Secure",
        "client_secret={}",
        "Bearer {}",
        "https://service.test/?access_token={}&q=2",
        "https://user:{}@service.test/",
        "mongodb+srv://synthetic-user:{}@db.example.test/database",
    ],
)
def test_text_does_not_keep_secrets(template: str) -> None:
    secret = "sentinel-secret"
    result = redact_text(template.format(secret))
    assert secret not in result
    assert "synthetic-user" not in result
    assert REDACTED in result


@pytest.mark.parametrize("layers", [0, 1, 2, 3])
def test_url_encoding_in_names_and_values(layers: int) -> None:
    secret = "synthetic&tail/part"
    encoded = "https://service.test/?%61pi%5Fkey=" + quote(secret, safe="")
    for _ in range(layers):
        encoded = quote(encoded, safe="")
    result = redact_text(encoded)
    assert "synthetic" not in result
    assert "tail/part" not in result
    assert REDACTED in result


def test_endpoint_hides_all_path_values_and_all_query_values() -> None:
    assert safe_endpoint("/items/private?unknown=secret") == (
        "/[REDACTED]/[REDACTED]"
    )
    assert safe_endpoint("?secret=1") == "/"
