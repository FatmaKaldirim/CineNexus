"""Source identifiers and non-mutating ISBN comparisons for Google Books."""

import re

from etl.utils.exceptions import DataValidationError
from etl.utils.isbn_utils import (
    isbn10_to_isbn13, normalize_isbn, validate_isbn10, validate_isbn13,
)


def volume_id(value: object) -> str:
    """Accept opaque, case-sensitive safe path segments."""
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise DataValidationError("Invalid Google Books Volume ID.")
    return value


def canonical_isbn(value: object) -> str:
    isbn = normalize_isbn(value)
    return isbn10_to_isbn13(isbn) if len(isbn) == 10 else isbn


def identifiers(info: dict) -> tuple[list[str], list[str]]:
    """Keep the two ISBN formats distinct, ignoring non-book identifiers."""
    rows = info.get("industryIdentifiers", [])
    values, issues = [], []
    if not isinstance(rows, list):
        return [], ["invalid_identifiers"]
    for row in rows:
        if not isinstance(row, dict):
            issues.append("invalid_identifier")
            continue
        kind = row.get("type")
        if kind not in ("ISBN_10", "ISBN_13"):
            continue
        valid = validate_isbn10 if kind == "ISBN_10" else validate_isbn13
        if not valid(row.get("identifier")):
            issues.append("invalid_isbn")
            continue
        value = normalize_isbn(row["identifier"])
        if value in values:
            issues.append("duplicate_isbn")
        else:
            values.append(value)
    if not values:
        issues.append("missing_isbn")
    return values, issues


def match_isbn(value: str, candidates: list[str]) -> str:
    """Compare checksummed values without merging Volume records."""
    if normalize_isbn(value) in candidates:
        return "exact"
    if any(canonical_isbn(value) == canonical_isbn(x) for x in candidates):
        return "equivalent"
    return "different" if candidates else "missing"
