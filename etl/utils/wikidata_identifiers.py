"""Strict allowlists for WDQS template substitutions."""

import re

from etl.utils.exceptions import DataValidationError

BASIC = ("P31", "P345", "P4947", "P648", "P675")
STANDARD = BASIC + ("P144", "P57", "P161", "P86", "P58", "P50", "P577", "P136")
FULL = STANDARD + ("P2130", "P2142", "P166", "P1411", "P212", "P957")
MUSIC = ("P406", "P436", "P658", "P434", "P4404", "P1902", "P2205", "P2207")
PERSON_IDS = ("P4985",)
ENTITY = "http://www.wikidata.org/entity/"


def checked(value: object, pattern: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise DataValidationError("Invalid Wikidata template parameter.")
    return value


def qid(value: object) -> str:
    return checked(value, r"Q[1-9][0-9]{0,17}")


def from_uri(value: object) -> str:
    if not isinstance(value, str) or not value.startswith(ENTITY):
        raise DataValidationError("Unexpected entity IRI.")
    return qid(value[len(ENTITY):])


def properties(values: tuple[str, ...]) -> tuple[str, ...]:
    if (not isinstance(values, (list, tuple)) or not 1 <= len(values) <= len(FULL)
            or any(v not in FULL + MUSIC + PERSON_IDS for v in values)):
        raise DataValidationError("Invalid Wikidata property selection.")
    return tuple(dict.fromkeys(values))


def limit(value: int, maximum: int) -> int:
    if type(value) is not int or not 1 <= value <= maximum:
        raise DataValidationError("Invalid Wikidata limit.")
    return value
