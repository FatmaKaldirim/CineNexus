"""Redact sensitive values at logging and exception boundaries."""

import re
from collections.abc import Mapping
from urllib.parse import unquote

REDACTED = "[REDACTED]"
_SENSITIVE_FIELDS = {
    "apikey", "accesstoken", "refreshtoken", "token", "authorization",
    "proxyauthorization", "clientsecret", "password", "passwordhash", "secret",
    "jwtsecret", "jwtsecretkey", "cookie", "setcookie", "key",
}
_FIELD = re.compile(
    r"""(?<![\w%.-])(?P<quote>['"]?)(?P<name>[\w%.-]+)(?P=quote)\s*[:=]\s*"""
)
_QUOTED_VALUE = re.compile(r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*" """.strip())
_END_OF_LINE = re.compile(r"[\r\n]")
_MONGO_URI = re.compile(r"(?i)\bmongodb(?:\+srv)?://[^\r\n]*")
_URL_USERINFO = re.compile(r"(?i)(\bhttps?://)[^\s/]*@")
_AUTH_VALUE = re.compile(r"(?i)\b(Bearer|Basic)\s+[^\s,'\";]+")


def _is_sensitive(name: str) -> bool:
    name = unquote(name).casefold()
    return name.replace("_", "").replace("-", "") in _SENSITIVE_FIELDS


def _redact_fields(text: str) -> str:
    parts = []
    cursor = 0
    for field in _FIELD.finditer(text):
        if field.start() < cursor or not _is_sensitive(field["name"]):
            continue
        start = field.end()
        quoted = _QUOTED_VALUE.match(text, start)
        line_break = _END_OF_LINE.search(text, start)
        end = (
            quoted.end() if quoted else
            line_break.start() if line_break else len(text)
        )
        parts.extend((text[cursor:start], REDACTED))
        cursor = end
    parts.append(text[cursor:])
    return "".join(parts)


def redact_text(value: str) -> str:
    """Mask labeled secrets, URI credentials and common auth values."""
    for _ in range(4):
        # Redact before decoding so encoded delimiters stay inside the value.
        value = _MONGO_URI.sub(f"mongodb://{REDACTED}", value)
        value = _URL_USERINFO.sub(rf"\1{REDACTED}@", value)
        value = _AUTH_VALUE.sub(rf"\1 {REDACTED}", value)
        value = _redact_fields(value)
        decoded = unquote(value)
        if decoded == value:
            break
        value = decoded
    else:
        # Never emit partially decoded text if more encoding layers remain.
        return REDACTED
    return value


def redact_value(value: object) -> object:
    """Redact structured values without modifying the caller's containers."""
    if isinstance(value, Mapping):
        return {
            key: REDACTED if _is_sensitive(str(key)) else redact_value(item)
            for key, item in value.items()
        }
    if isinstance(value, (tuple, list)):
        items = [redact_value(item) for item in value]
        return tuple(items) if isinstance(value, tuple) else items
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, bytes):
        return redact_text(value.decode("utf-8", errors="replace"))
    return value


def safe_label(value: str) -> str:
    """Keep sanitized metadata on one line."""
    return " ".join(redact_text(value).splitlines())


def safe_endpoint(endpoint: str) -> str:
    """Represent path shape without exposing path values or the query."""
    path = endpoint.partition("?")[0].partition("#")[0]
    segments = sum(bool(segment) for segment in path.split("/"))
    return "/" + "/".join([REDACTED] * segments)
