"""Deterministic validation of Open Library record and ISBN identifiers."""

import pytest

from etl.utils.exceptions import DataValidationError
from etl.utils.isbn_utils import (
    isbn10_to_isbn13,
    normalize_isbn,
    validate_isbn,
    validate_isbn10,
    validate_isbn13,
)
from etl.utils.open_library_identifiers import (
    filter_editions_by_language,
    normalize_image_id,
    normalize_olid,
    reference_ids,
    search_language,
    source_language,
    source_text,
)


@pytest.mark.parametrize(("value", "kind", "expected"), [
    ("OL893414W", "work", "OL893414W"),
    ("/works/OL12345678901234567890W", "work", "OL12345678901234567890W"),
    ("/books/OL7353617M", "edition", "OL7353617M"),
    ("/authors/OL79034A", "author", "OL79034A"),
    ("OL79034A", "author", "OL79034A"),
])
def test_identifier_formats(value, kind, expected):
    assert normalize_olid(value, kind) == expected


@pytest.mark.parametrize("value", [
    None, "", " ", "XL1W", "OLW", "OL-2W", "OL1M", "OL1A", "OL1w", "OL１W",
    "OL1W\n", "OL1W#part", "OL1W?q=2", "/authors/OL1W", "/works/../OL1W",
    "/works/%4fL1W", r"/works/\OL1W", "//example.org/works/OL1W",
    "https://openlibrary.org/works/OL1W", "/works/OL1W.json",
])
def test_invalid_identifier(value):
    with pytest.raises(DataValidationError):
        normalize_olid(value, "work")


@pytest.mark.parametrize("value", [True, False, -1, 0, 4.5, "", "../4", "4?x", "٤"])
def test_invalid_image_ids(value):
    with pytest.raises(DataValidationError):
        normalize_image_id(value)


@pytest.mark.parametrize(("value", "canonical"), [
    ("0143111582", "0143111582"), ("0-14-311158-2", "0143111582"),
    ("978-0-14-311158-0", "9780143111580"),
    ("978 0 14 311158 0", "9780143111580"),
    ("0-8044-2957-x", "080442957X"), ("9791090636071", "9791090636071"),
])
def test_isbn_normalization(value, canonical):
    assert normalize_isbn(value) == canonical
    assert validate_isbn(value)
    assert validate_isbn10(value) is (len(canonical) == 10)
    assert validate_isbn13(value) is (len(canonical) == 13)


@pytest.mark.parametrize("value", [
    "", None, 143111582, 9780143111580, True, "0143111580", "9780143111581",
    "978014311158", "978014311158X", "978014311158٠", "0143111582\n",
    "0000000000000", "ISBN:0143111582", "9780143111580/../a",
])
def test_invalid_isbn(value):
    assert not validate_isbn(value)
    with pytest.raises(DataValidationError):
        normalize_isbn(value)


def test_isbn_conversion():
    assert isbn10_to_isbn13("0-14-311158-2") == "9780143111580"
    assert isbn10_to_isbn13("080442957X") == "9780804429573"
    with pytest.raises(DataValidationError):
        isbn10_to_isbn13("9791090636071")


@pytest.mark.parametrize(("value", "code"), [("tr-TR", "tr"), ("EN", "en"), ("fr", "fr")])
def test_search_languages(value, code):
    assert search_language(value) == code


@pytest.mark.parametrize("value", ["eng", "zz", "tr-TR-TR", "", "/languages/eng", "en\n"])
def test_invalid_search_languages(value):
    with pytest.raises(DataValidationError):
        search_language(value)


def test_source_language_and_exact_edition_filter():
    edition = {"languages": [{"key": "/languages/tur"}, "/languages/fre"]}
    english = {"languages": ["eng"]}
    assert source_language({"key": "/languages/fre"}) == "fre"
    assert filter_editions_by_language([edition, english, {}], "tur") == [edition]
    assert edition["languages"] == [{"key": "/languages/tur"}, "/languages/fre"]
    with pytest.raises(DataValidationError):
        source_language("/languages/../../tur")


def test_references_and_text_are_read_without_rewriting_source():
    raw = [
        "/authors/OL2A", {"key": "/authors/OL3A"},
        {"author": {"key": "/authors/OL2A"}, "role": "editor"},
        {"author": {"key": "/works/OL2W"}}, {"author": "OL4A"}, {},
    ]
    assert reference_ids(raw, "author") == ["OL2A", "OL3A", "OL4A"]
    assert source_text("text") == "text"
    assert source_text({"type": "/type/text", "value": "text"}) == "text"
    assert source_text({"value": 42}) is None
    assert raw[2]["role"] == "editor"
