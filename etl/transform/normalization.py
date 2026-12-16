"""Typed source projections. Keep original values and reason codes separate."""

import re
import unicodedata
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from time import perf_counter
from urllib.parse import urlsplit

import numpy as np
import pandas as pd

from etl.clients.musicbrainz_client import mbid
from etl.clients.spotify_client import spotify_id
from etl.clients.tmdb_client import TMDbClient, _IMAGE, is_tmdb_id
from etl.extract.google_books_extractor import safe_link
from etl.extract.spotify_extractor import link
from etl.transform.cleaning import ABSENT, RULES, _read
from etl.utils.exceptions import DataValidationError
from etl.utils.google_books_identifiers import volume_id
from etl.utils.isbn_utils import normalize_isbn
from etl.utils.open_library_identifiers import normalize_olid, search_language
from etl.utils.wikidata_identifiers import from_uri, qid

# ISO 3166-1 alpha-2 snapshot from the project's tzdata/zoneinfo/iso3166.tab.
COUNTRIES = frozenset("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL
BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV
CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD
GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM
IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK
LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW
MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR
PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS
ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY
UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW
""".split())
LANG = dict(eng="en", tur="tr", fra="fr", fre="fr", deu="de", ger="de", spa="es",
            ita="it", jpn="ja", por="pt", rus="ru", ara="ar", zho="zh", kor="ko")
DTYPES = dict(year="Int32", integer="Int64", minutes="Int64", ms="Int64", tmdb="Int64",
              score="Float64", decimal="Float64", boolean="boolean", money="object",
              nested="object", utc="datetime64[ns, UTC]")
UNITS = dict(minutes="min", ms="ms", score="0–10", money="source_currency", utc="UTC")
NUMBERS = {"integer", "minutes", "ms", "year", "decimal", "score", "money"}
IDS = {"imdb", "tmdb", "spotify", "musicbrainz", "google_books", "wikidata",
       "work", "edition", "author", "isbn10", "isbn13", "isrc"}


class Ambiguous(ValueError):
    """The source does not supply enough information to choose a representation."""


def text_value(value: str, *, prose: bool = False) -> str:
    """NFC keeps accents. Only compact whitespace in short labels."""
    if not isinstance(value, str):
        raise ValueError
    clean = "".join(c for c in unicodedata.normalize("NFC", value)
                    if unicodedata.category(c) != "Cc" or c in "\n\r\t")
    result = clean.strip() if prose else " ".join(clean.split())
    if not result:
        raise ValueError
    return result


def calendar(value: object, order: str | None = None) -> str:
    """Validate calendar components without filling a missing day or month."""
    raw = str(value).strip()
    if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", raw):
        if order not in ("DMY", "MDY"):
            raise Ambiguous
        return datetime.strptime(raw, "%d/%m/%Y" if order == "DMY" else "%m/%d/%Y").date().isoformat()
    if not re.fullmatch(r"[0-9]{4}(-[0-9]{2}){0,2}", raw):
        raise ValueError
    parts = list(map(int, raw.split("-")))
    if parts[0] == 0 or len(parts) > 1 and not 1 <= parts[1] <= 12:
        raise ValueError
    if len(parts) == 3:
        date(*parts)
    return raw


def _edition_date(value: object, order: str | None) -> str:
    """Parse English month names independently of the operating system locale."""
    months = ("January February March April May June July August September October November "
              "December").split()
    names = {key.lower(): i for i, name in enumerate(months, 1) for key in (name, name[:3])}
    match = re.fullmatch(r"([A-Za-z]+) ([0-9]{1,2}), ([0-9]{4})", str(value).strip())
    if match and match[1].lower() in names:
        return date(int(match[3]), names[match[1].lower()], int(match[2])).isoformat()
    return calendar(value, order)


def number(value: object, kind: str, style: str = "plain") -> int | float | Decimal:
    """Interpret separators only when a caller supplies the source convention."""
    if isinstance(value, (bool, np.bool_)) or style not in ("plain", "en", "comma"):
        raise ValueError
    raw = str(value).strip()
    if isinstance(value, str) and "," in raw:
        if style == "en" and re.fullmatch(r"[0-9]{1,3}(,[0-9]{3})+(\.[0-9]+)?", raw):
            raw = raw.replace(",", "")
        elif style == "comma" and re.fullmatch("[0-9]+,[0-9]+", raw):
            raw = raw.replace(",", ".")
        else:
            raise Ambiguous
    elif style == "comma" and isinstance(value, str) and "." in raw:
        raise Ambiguous
    if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", raw):
        raise ValueError
    amount = Decimal(raw)
    if kind == "money":
        return amount
    if kind in ("decimal", "score"):
        if kind == "score" and amount > 10:
            raise ValueError
        result = float(pd.to_numeric(raw, errors="raise"))
        if not np.isfinite(result):
            raise ValueError
        return result
    if amount != amount.to_integral_value() or amount > np.iinfo(np.int64).max:
        raise ValueError
    if kind == "year" and not 1 <= amount <= 9999:
        raise ValueError
    return int(amount)


def identity(value: object, kind: str) -> str | int:
    """Validate opaque keys with source helpers before any text transformations."""
    if kind == "tmdb":
        if isinstance(value, str) and re.fullmatch("[1-9][0-9]*", value):
            value = int(value)
        if is_tmdb_id(value) and value <= np.iinfo(np.int64).max:
            return value
    elif kind == "imdb" and re.fullmatch(r"(tt|nm)[0-9]{7,}", str(value)):
        return str(value)
    elif kind in ("work", "edition", "author"):
        return normalize_olid(value, kind)
    elif kind in ("isbn10", "isbn13"):
        code = normalize_isbn(value)
        if len(code) == int(kind[-2:]):
            return code
    elif kind == "isrc" and re.fullmatch("[A-Z]{2}[A-Z0-9]{3}[0-9]{7}", str(value)):
        return str(value)
    elif kind == "wikidata":
        return from_uri(value) if str(value).startswith("http:") else qid(value)
    elif kind in ("musicbrainz", "spotify", "google_books"):
        return {"musicbrainz": mbid, "spotify": spotify_id, "google_books": volume_id}[kind](value)
    raise ValueError


def country(value: object) -> str:
    code = str(value).upper()
    if code not in COUNTRIES:
        raise ValueError
    return code


def language(value: str) -> str:
    """Respect a regional suffix. Unmapped codes stay available in the original."""
    if not isinstance(value, str):
        raise ValueError
    base, sep, region = value.removeprefix("/languages/").lower().partition("-")
    code = search_language(LANG.get(base, base))
    return code + ("-" + country(region) if sep else "")


def reference(value: str, source: str) -> str:
    """Accept only source-specific HTTPS hosts. This function never fetches data."""
    if not isinstance(value, str) or re.search(r"[\s\\\x00-\x1f]", value):
        raise ValueError
    url = urlsplit(value)
    hosts = {"spotify": {"open.spotify.com", "i.scdn.co", "p.scdn.co"},
             "tmdb": {"www.themoviedb.org", "themoviedb.org", "image.tmdb.org",
                      "www.youtube.com", "vimeo.com"},
             "open_library": {"openlibrary.org", "covers.openlibrary.org"},
             "musicbrainz": {"musicbrainz.org", "coverartarchive.org"},
             "wikidata": {"www.wikidata.org"}, "imdb": {"www.imdb.com"}}
    if (url.scheme != "https" or not url.path.strip("/") or url.fragment
            or ".." in url.path.split("/") or re.search(r"(?i)(token|secret|key|signature)=", url.query)):
        raise ValueError
    if source == "google_books" and safe_link(value):
        return value
    if url.netloc == "open.spotify.com" and not re.fullmatch(
            r"/(artist|album|track)/[A-Za-z0-9]{22}", url.path):
        raise ValueError
    if url.netloc in hosts.get(source, set()):
        return value
    raise ValueError

# Each profile maps original paths to a projected name and a converter.
COMMON = {
    "fetched_at": "fetched_at utc", "collected_at": "collected_at utc",
    "updated_at": "updated_at utc", "source_updated_at": "source_updated_at utc",
}
PROFILES = {
    "imdb": {
        "tconst": "imdb_id imdb", "primaryTitle": "title text", "originalTitle": "original_title text",
        "isAdult": "is_adult boolean", "startYear": "start_year year", "endYear": "end_year year",
        "runtimeMinutes": "runtime_minutes minutes", "averageRating": "imdb_rating score",
        "numVotes": "imdb_vote_count integer", "genres": "genres nested",
    },
    "tmdb": {
        "id": "tmdb_id tmdb", "imdb_id": "imdb_id imdb", "movie_id": "movie_id tmdb",
        "wikidata_id": "wikidata_id wikidata", "provider_id": "provider_id tmdb",
        "release_date": "release_date date", "birthday": "birth_date date", "deathday": "death_date date",
        "budget": "budget money", "revenue": "revenue money", "worldwide_gross": "worldwide_gross money",
        "currency": "currency currency", "runtime": "runtime_minutes minutes",
        "vote_average": "tmdb_rating score", "vote_count": "tmdb_vote_count integer",
        "popularity": "popularity decimal", "movie_count": "movie_count integer",
        "original_language": "original_language language", "country": "availability_country country",
        "birth_country": "birth_country country", "adult": "adult boolean",
        "link": "provider_url url", "homepage": "homepage url", "trailer_url": "trailer_url url",
        "overview": "overview prose", "biography": "biography prose",
    },
    "open_library": {
        "first_publish_year": "first_publish_year year", "first_publish_date": "first_publish_date date",
        "publish_date": "edition_date date", "number_of_pages": "page_count integer",
        "author_id": "author_id author", "description": "description prose",
        "cover_url": "cover_url url",
    },
    "google_books": {
        "id": "volume_id google_books", "volumeInfo.title": "title text",
        "volumeInfo.publishedDate": "published_date date", "volumeInfo.pageCount": "page_count integer",
        "volumeInfo.language": "language language", "volumeInfo.description": "description prose",
        "volumeInfo.previewLink": "preview_url url", "volumeInfo.infoLink": "info_url url",
        "volumeInfo.authors": "authors nested", "volumeInfo.industryIdentifiers": "identifiers nested",
        "volumeInfo.imageLinks": "image_links nested", "volumeInfo.categories": "categories nested",
    },
    "wikidata": {
        "item.value": "item_id wikidata", "source_id": "qid wikidata",
        "value.xml:lang": "language language", "data.label": "label text",
        "prop.value": "property_uri opaque", "value.value": "claim_value opaque",
    },
    "musicbrainz": {
        "id": "mbid musicbrainz", "recording.id": "recording_id musicbrainz",
        "release-group.id": "release_group_id musicbrainz", "length": "duration_ms ms",
        "date": "release_date date", "first-release-date": "first_release_date date",
        "track-count": "track_count integer", "recording.title": "recording_title text",
        "cover_url": "cover_url url",
    },
    "spotify": {
        "id": "spotify_id spotify", "album_id": "album_id spotify", "isrc": "isrc isrc",
        "release_date": "release_date date", "duration_ms": "duration_ms ms",
        "popularity": "popularity decimal", "total_tracks": "track_count integer",
        "spotify_url": "spotify_url url", "album_url": "album_url url",
        "preview_url": "preview_url url", "cover_url": "cover_url url",
    },
}
LABELS = "title name original_title album_name character job provider_name department tagline".split()
LISTS = ("genres cast crew directors keywords production_countries production_companies "
         "spoken_languages origin_country authors isbn_10 isbn_13 languages artists media "
         "artist-credit tracks soundtrack providers isrcs videos credits flatrate rent buy ads free "
         "works covers").split()


def profile(source: str, category: str) -> dict[str, str]:
    """Return source-specific paths, including common optional metadata."""
    if category not in RULES[source]:
        raise ValueError("Unknown category")
    fields = COMMON | {k: k+" text" for k in LABELS} | {k: k+" nested" for k in LISTS}
    if source == "open_library":
        fields["key"] = category+"_id "+category
    if source == "tmdb":
        for name in ("profile_path", "poster_path", "backdrop_path", "logo_path"):
            fields[name] = name+" image"
    return fields | PROFILES[source]


def _nested(value: object, field: str, source: str) -> object:
    """Validate structured children while preserving positions and object boundaries."""
    if isinstance(value, list):
        return [_nested(item, field, source) for item in value]
    if isinstance(value, dict):
        out = deepcopy(value)
        for key, item in value.items():
            if item is None:
                continue
            if key in ("name", "title", "character", "job"):
                if isinstance(item, str) and not item.strip():
                    out[key] = None
                else:
                    out[key] = text_value(item)
            elif key == "iso_3166_1":
                out[key] = country(item)
            elif key == "iso_639_1" or key == "key" and field == "languages":
                out[key] = language(item)
            elif key == "key" and field in ("author", "authors", "works"):
                out[key] = normalize_olid(item, "work" if field == "works" else "author")
            elif key == "identifier" and value.get("type") in ("ISBN_10", "ISBN_13"):
                out[key] = identity(item, "isbn"+value["type"][-2:])
            elif field == "volumeInfo.imageLinks":
                out[key] = reference(item, source)
            elif key == "track-count" and source == "musicbrainz":
                out[key] = number(item, "integer")
            elif key == "length" and source == "musicbrainz":
                out["duration_ms"] = number(item, "ms")
            elif key == "id" and source in ("spotify", "musicbrainz", "tmdb"):
                if field not in ("videos", "results"):
                    out[key] = identity(item, source)
            elif key == "provider_id" and source == "tmdb":
                out[key] = identity(item, "tmdb")
            elif key == "spotify_url" and source == "spotify":
                out[key] = _spotify_link(item, "artist", value.get("id"))
            elif isinstance(item, (list, dict)):
                out[key] = _nested(item, key, source)
        if source == "tmdb" and "site" in value and "key" in value:
            url = TMDbClient.build_video_url(value["site"], value["key"])
            if url:
                out["trailer_url"] = url
        return out
    if field in ("isbn_10", "isbn_13", "isrcs"):
        return identity(value, "isrc" if field == "isrcs" else field.replace("_", ""))
    if field == "languages":
        return language(value)
    if field == "origin_country":
        return country(value)
    if isinstance(value, str):
        return text_value(value)
    return value


def _spotify_link(value: str, kind: str, key: object) -> str:
    reference(value, "spotify")
    verified = link(kind, {"type": kind, "id": key, "external_urls": {"spotify": value}})
    if not verified:
        raise ValueError
    return verified


def _convert(value, kind, field, source, category, row, style, order):
    if kind in NUMBERS:
        return number(value, kind, style)
    if kind in IDS:
        return identity(value, kind)
    if kind == "boolean":
        values = {"true": True, "false": False, "1": True, "0": False}
        return values[str(value).strip().lower()]
    if kind == "date":
        if source == "open_library":
            return _edition_date(value, order)
        normalized = calendar(value, order)
        if source == "spotify" and field == "release_date":
            precision = row.get("date_precision")
            if isinstance(precision, str) and precision != ("year", "month", "day")[normalized.count("-")]:
                raise Ambiguous
        return normalized
    if kind == "utc":
        if isinstance(value, str) and not re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(:[0-9]{2}(\.[0-9]+)?)?(Z|[+-][0-9]{2}:?[0-9]{2})?", value):
            raise Ambiguous
        if not isinstance(value, (str, datetime)):
            raise ValueError
        stamp = pd.to_datetime(value, errors="raise", format="ISO8601")
        if pd.isna(stamp) or stamp.tzinfo is None:
            raise Ambiguous
        return stamp.tz_convert("UTC").as_unit("ns")
    if kind == "language":
        return language(value)
    if kind == "country":
        return country(value)
    if kind == "currency":
        if str(value).upper() not in {"USD", "EUR", "GBP", "TRY", "JPY", "CAD", "AUD", "INR"}:
            raise Ambiguous
        return str(value).upper()
    if kind == "url":
        if source == "spotify" and field in ("cover_url", "preview_url"):
            expected = "i.scdn.co" if field == "cover_url" else "p.scdn.co"
            if not isinstance(value, str) or urlsplit(value).netloc != expected:
                raise ValueError
        if source == "spotify" and field in ("spotify_url", "album_url"):
            album = field == "album_url"
            entity = "album" if album else category.removesuffix("_candidates")
            return _spotify_link(value, entity, row.get("album_id" if album else "id"))
        return reference(value, source)
    if kind == "image":
        if not isinstance(value, str) or not _IMAGE.fullmatch(value):
            raise ValueError
        return value
    if kind == "nested":
        if field in ("videos", "credits", "keywords", "volumeInfo.imageLinks"):
            if not isinstance(value, (list, dict)):
                raise ValueError
        elif not isinstance(value, list) and not (field == "genres" and source == "imdb"):
            raise ValueError
        if source == "imdb" and field == "genres" and isinstance(value, str):
            value = value.split(",")
        if not isinstance(value, (list, dict)):
            raise ValueError
        return _nested(value, field, source)
    if kind == "opaque":
        if not isinstance(value, str):
            raise ValueError
        return value
    if kind == "prose" and isinstance(value, dict):
        value = value.get("value")
    return text_value(value, prose=kind == "prose")

@dataclass
class Normalized:
    """The caller keeps original input, typed columns, and local review positions."""

    original: pd.DataFrame
    frame: pd.DataFrame
    issues: list[tuple[int, str, str]]
    report: dict


def normalize(frame: pd.DataFrame, source: str, category: str, *, dry_run: bool = False,
              number_style: str = "plain", date_order: str | None = None) -> Normalized:
    """Produce a nullable projection. Only allowlisted field names enter statistics."""
    start = perf_counter()
    if not frame.columns.is_unique:
        raise ValueError("Duplicate input columns would lose source values")
    fields = profile(source, category)
    output = frame.copy()
    rows = frame.to_dict("records") if len(frame.columns) else [{} for _ in frame.index]
    issues, stats, counts = [], {}, Counter()
    # Only source-declared paths can affect report keys.
    for path, spec in fields.items():
        target, kind = spec.split()
        if path not in frame and path.split(".")[0] not in frame:
            continue
        values = [_read(row, path) for row in rows]
        if path not in frame and all(v is ABSENT for v in values):
            continue
        converted, outcomes = [], Counter()
        for pos, value in enumerate(values):
            if (value is ABSENT or (pd.api.types.is_scalar(value) and pd.isna(value))
                    or isinstance(value, str) and (not value.strip()
                    or source == "imdb" and value == r"\N"
                    or kind in NUMBERS and value.strip().lower() in {"n/a", "unknown", "null"})):
                converted.append(pd.NA)
                outcomes["missing"] += 1
                continue
            try:
                item = _convert(value, kind, path, source, category, rows[pos], number_style, date_order)
            except (ValueError, TypeError, KeyError, OverflowError, DataValidationError) as exc:
                reason = ("ambiguous" if isinstance(exc, Ambiguous) else
                          "invalid_date" if kind in ("date", "utc", "year") else
                          "invalid_number" if kind in NUMBERS else
                          "invalid_id" if kind in IDS or path in ("isbn_10", "isbn_13", "isrcs",
                          "volumeInfo.industryIdentifiers") else "invalid_"+kind)
                issues.append((pos, path, reason))
                outcomes[reason] += 1
                outcomes["failed"] += 1
                converted.append(pd.NA)
                continue
            if kind == "money" and item == 0 and source == "tmdb":
                outcomes["unconfirmed_zero"] += 1
            converted.append(item)
            outcomes["success"] += 1
        dtype = DTYPES.get(kind, "string")
        output[target] = pd.Series(converted, index=frame.index, dtype=dtype)
        if kind == "ms":
            output["duration_seconds"] = pd.Series(
                [Decimal(v).scaleb(-3) if v is not pd.NA else pd.NA for v in converted],
                index=frame.index, dtype=object)
            outcomes["unit_conversions"] = outcomes["success"]
        if kind == "date":
            output[target+"_precision"] = pd.array([
                ("year", "month", "day")[v.count("-")] if v is not pd.NA else pd.NA
                for v in converted], dtype="string")
            if target == "release_date":
                output["release_year"] = pd.array(
                    [int(v[:4]) if v is not pd.NA else pd.NA for v in converted], dtype="Int32")
        if kind == "text":
            output[target+"_search"] = output[target].str.casefold()
        if kind == "money":
            output[target+"_zero_unconfirmed"] = pd.array(
                [v == 0 and source == "tmdb" if v is not pd.NA else pd.NA for v in converted],
                dtype="boolean")
        if sum(outcomes[k] for k in ("success", "failed", "missing")) != len(frame):
            raise RuntimeError("Invalid field totals")
        counts.update(outcomes)
        stats[path] = dict(target=target, converter=kind, unit=UNITS.get(kind),
                           missing_rule="preserve_nullable", validation=kind,
                           before=str(frame[path].dtype) if path in frame else "nested",
                           after=str(output[target].dtype), outcomes=dict(outcomes))
    if not output.index.equals(frame.index):
        raise RuntimeError("Row alignment changed")
    for name in ("success", "missing", "failed", "invalid_date", "invalid_number",
                 "invalid_id", "ambiguous", "unit_conversions"):
        counts.setdefault(name, 0)
    counts["review_rows"] = len({i for i, _, _ in issues})
    report = dict(source=source, category=category, utc=datetime.now(UTC).isoformat(),
                  rows_before=len(frame), rows_after=len(output), dry_run=dry_run,
                  counts=dict(counts), fields=stats, number_style=number_style, date_order=date_order,
                  bytes_before=int(frame.memory_usage(deep=True).sum()),
                  bytes_after=int(output.memory_usage(deep=True).sum()),
                  seconds=round(perf_counter()-start, 6))
    return Normalized(frame.copy(), frame.copy() if dry_run else output, issues, report)
