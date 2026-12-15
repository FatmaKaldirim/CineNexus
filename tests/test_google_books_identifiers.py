"""Source ID and ISBN contract."""

import pytest

from etl.utils.exceptions import DataValidationError
from etl.utils.google_books_identifiers import identifiers, match_isbn, volume_id


@pytest.mark.parametrize("bad", [None, True, 12, "", " ", "\t", "x\n", "..", "x.y",
                                 "/x", "\\x", "x%2f", "?x", "https://evil", "x#y", "a"*129])
def test_bad_id(bad):
    with pytest.raises(DataValidationError):
        volume_id(bad)


@pytest.mark.parametrize("good", ["daWMEAAAQBAJ", "aB-1_", "00", "Z"])
def test_opaque_id(good):
    assert volume_id(good) == good


def test_typed_identifiers():
    row = {"type": "ISBN_10", "identifier": "0-14311 1582"}
    info = {"industryIdentifiers": [row, row, dict(row, type="OTHER"),
                                    dict(row, type="ISBN_13"), dict(row, type="ISSN")]}
    values, issues = identifiers(info)
    assert values == ["0143111582"]
    assert issues == ["duplicate_isbn", "invalid_isbn"]
    assert row["identifier"] == "0-14311 1582"


@pytest.mark.parametrize("values,expected", [
    ([], "missing"), (["0143111582"], "exact"), (["9780143111580"], "equivalent"),
    (["9780306406157"], "different"),
])
def test_matches(values, expected):
    assert match_isbn("0143111582", values) == expected
