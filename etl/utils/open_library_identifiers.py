"""Open Library identifier and source reference readers."""

import re
from collections.abc import Iterable, Mapping

from etl.utils.exceptions import DataValidationError

_PATHS = {"work": ("works", "W"), "edition": ("books", "M"),
          "author": ("authors", "A")}
_IDENTIFIERS = {
    entity: re.compile(rf"(?:/{path}/)?(OL[0-9]+{suffix})")
    for entity, (path, suffix) in _PATHS.items()
}
_LANGUAGE = re.compile(r"(?:/languages/)?([a-z]{3})")
_ISO_639_1 = frozenset("""
aa ab ae af ak am an ar as av ay az ba be bg bh bi bm bn bo br bs ca ce ch
co cr cs cu cv cy da de dv dz ee el en eo es et eu fa ff fi fj fo fr fy ga
gd gl gn gu gv ha he hi ho hr ht hu hy hz ia id ie ig ii ik io is it iu ja
jv ka kg ki kj kk kl km kn ko kr ks ku kv kw ky la lb lg li ln lo lt lu lv
mg mh mi mk ml mn mr ms mt my na nb nd ne ng nl nn no nr nv ny oc oj om
or os pa pi pl ps pt qu rm rn ro ru rw sa sc sd se sg si sk sl sm sn so sq
sr ss st su sv sw ta te tg th ti tk tl tn to tr ts tt tw ty ug uk ur uz ve
vi vo wa wo xh yi yo za zh zu
""".split())


def normalize_olid(value: object, entity: str) -> str:
    """Accept a bare ID or the matching canonical resource path."""
    pattern = _IDENTIFIERS.get(entity)
    match = pattern.fullmatch(value) if pattern and isinstance(value, str) else None
    if match is None:
        raise DataValidationError("Invalid Open Library record identifier.")
    return match[1]


def normalize_image_id(value: object) -> str:
    """Validate a positive Cover/Photo ID, excluding booleans."""
    if type(value) is int and value > 0 and value.bit_length() <= 64:
        return str(value)
    if isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,19}", value):
        return value
    raise DataValidationError("Invalid Open Library image identifier.")


def search_language(value: object) -> str:
    """Use a supported ISO 639-1 language, optionally with a region."""
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z]{2}(?:-[A-Za-z]{2})?", value):
        code = value[:2].lower()
        if code in _ISO_639_1:
            return code
    raise DataValidationError("Search language must use an ISO 639-1 code.")


def source_language(value: object) -> str:
    """Read a three-letter source code or a canonical language path."""
    if isinstance(value, Mapping):
        value = value.get("key")
    match = _LANGUAGE.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise DataValidationError("Invalid Open Library source language.")
    return match[1]


def reference_value(value: object, entity: str) -> object:
    """Read direct and nested author-role references."""
    if isinstance(value, Mapping):
        value = value.get("author", value) if entity == "author" else value
        if isinstance(value, Mapping):
            value = value.get("key")
    return value


def reference_ids(values: object, entity: str) -> list[str]:
    """Return unique valid references in source order."""
    result: dict[str, None] = {}
    if isinstance(values, list):
        for item in values:
            try:
                result[normalize_olid(reference_value(item, entity), entity)] = None
            except DataValidationError:
                continue
    return list(result)


def source_languages(values: object) -> list[str]:
    """Return known source codes in order, leaving the payload untouched."""
    result: dict[str, None] = {}
    if isinstance(values, list):
        for item in values:
            try:
                result[source_language(item)] = None
            except DataValidationError:
                continue
    return list(result)


def filter_editions_by_language(
    editions: Iterable[dict], language: str
) -> list[dict]:
    """Select editions with the exact three-letter source language."""
    code = source_language(language)
    return [
        edition for edition in editions
        if code in source_languages(edition.get("languages"))
    ]


def source_text(value: object) -> str | None:
    """Read plain or structured Open Library text as supplied."""
    if isinstance(value, Mapping):
        value = value.get("value")
    return value if isinstance(value, str) else None
