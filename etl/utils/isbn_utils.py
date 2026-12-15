"""ISBN syntax, checksums and lossless ISBN-10 to ISBN-13 conversion."""

import re

from etl.utils.exceptions import DataValidationError

_ISBN10 = re.compile(r"[0-9]{9}[0-9X]")
_ISBN13 = re.compile(r"97[89][0-9]{10}")


def _compact(value: object) -> str:
    if not isinstance(value, str) or len(value) > 64:
        return ""
    return value.replace(" ", "").replace("-", "").upper()


def validate_isbn10(value: object) -> bool:
    """Check a formatted ISBN-10, including an optional final X."""
    isbn = _compact(value)
    return bool(_ISBN10.fullmatch(isbn)) and sum(
        (10 - index) * (10 if digit == "X" else int(digit))
        for index, digit in enumerate(isbn)
    ) % 11 == 0


def _check_digit(digits: str) -> int:
    return -sum(
        int(digit) * (1 if index % 2 == 0 else 3)
        for index, digit in enumerate(digits)
    ) % 10


def validate_isbn13(value: object) -> bool:
    """Check the 978/979 book prefix and the ISBN-13 check digit."""
    isbn = _compact(value)
    return bool(_ISBN13.fullmatch(isbn)) and _check_digit(isbn[:-1]) == int(
        isbn[-1]
    )


def validate_isbn(value: object) -> bool:
    """Return whether either ISBN checksum is valid."""
    return validate_isbn10(value) or validate_isbn13(value)


def normalize_isbn(value: object) -> str:
    """Return a checksum-validated ISBN string without spaces or hyphens."""
    if not validate_isbn(value):
        raise DataValidationError("Invalid ISBN format or checksum.")
    return _compact(value)


def isbn10_to_isbn13(value: object) -> str:
    """Calculate the 978 ISBN-13 corresponding to a valid ISBN-10."""
    if not validate_isbn10(value):
        raise DataValidationError("A valid ISBN-10 is required.")
    prefix = "978" + _compact(value)[:-1]
    return prefix + str(_check_digit(prefix))
