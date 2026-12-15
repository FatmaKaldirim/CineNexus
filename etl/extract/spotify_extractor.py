"""In-memory soundtrack candidates. No automatic film associations."""

import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

from etl.clients.spotify_client import KINDS, SpotifyClient, spotify_id, text
from etl.utils.exceptions import DataValidationError


def _obj(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value: object) -> list:
    return value if isinstance(value, list) else []


def link(kind: str, row: dict) -> str | None:
    """Require matching source type and ID, dropping tracking parameters."""
    if kind not in KINDS or row.get("type") != kind:
        return None
    raw = _obj(row.get("external_urls")).get("spotify")
    try:
        canonical = f"https://open.spotify.com/{kind}/{spotify_id(row.get('id'))}"
    except DataValidationError:
        return None
    if raw is None:
        return canonical if row.get("uri") == f"spotify:{kind}:{row['id']}" else None
    if isinstance(raw, str) and raw.partition("?")[0] == canonical:
        return canonical
    return None


def _media(raw: object, host: str) -> str | None:
    if isinstance(raw, str) and raw.startswith("https://" + host + "/"):
        if raw.isprintable() and not urlsplit(raw).fragment:
            return raw
    return None


def metadata(kind: str, row: dict) -> dict:
    """Select catalog fields without storing the HTTP response."""
    if kind not in KINDS or row.get("type") != kind:
        raise DataValidationError("Unexpected catalog type.")
    identifier = spotify_id(row.get("id"))
    album = row if kind == "album" else _obj(row.get("album"))
    credits = [row] if kind == "artist" else _list(row.get("artists"))
    images = _list(album.get("images"))
    return dict(
        id=identifier, name=row.get("name"), spotify_url=link(kind, row),
        album_id=album.get("id"), album_name=album.get("name"), album_url=link("album", album),
        release_date=album.get("release_date"), date_precision=album.get("release_date_precision"),
        cover_url=_media(_obj(images[0]).get("url"), "i.scdn.co") if images else None,
        artists=[dict(id=a.get("id"), name=a.get("name"), spotify_url=link("artist", a))
                 for a in credits if isinstance(a, dict)],
        duration_ms=row.get("duration_ms"), isrc=_obj(row.get("external_ids")).get("isrc"),
        preview_url=_media(row.get("preview_url"), "p.scdn.co"), popularity=row.get("popularity"),
    )


def _record(kind: str, data: dict) -> dict:
    return dict(source="spotify", entity_type=kind, source_id=data.get("id"),
                fetched_at=datetime.now(UTC).isoformat(), data=data,
                quality_issues=[], errors=[], status="success")


class SpotifyExtractor:
    def __init__(self, client: SpotifyClient | None = None) -> None:
        self._owned = client is None
        self.client = SpotifyClient() if client is None else client

    def __enter__(self):
        return self

    def __exit__(self, *args):
        if self._owned:
            self.client.close()

    def extract_entity(self, kind: str, identifier: str) -> dict:
        result = _record(kind, metadata(kind, self.client.get_detail(kind, identifier)))
        for field in ("name", "spotify_url"):
            if not result["data"][field]:
                result["quality_issues"].append("missing_" + field)
        return result

    def extract_candidates(self, kind: str, *, film: str | None = None,
                           track: str | None = None, album: str | None = None,
                           composer: str | None = None, artist: str | None = None,
                           year: int | None = None, isrc: str | None = None) -> dict:
        if year is not None and (type(year) is not int or not 1000 <= year <= 9999):
            raise DataValidationError("Invalid release year.")
        if isrc is not None and (kind != "track" or not isinstance(isrc, str)
                                 or not re.fullmatch("[A-Z]{2}[A-Z0-9]{3}[0-9]{7}", isrc)):
            raise DataValidationError("Invalid ISRC.")
        if (track is not None and kind != "track") or (kind == "artist" and (album or film)):
            raise DataValidationError("Unsupported filter combination.")
        fields = (("album", film), ("track", track), ("album", album),
                  ("artist", composer), ("artist", artist), ("isrc", isrc))
        parts = [key + ":" + text(value) for key, value in fields if value is not None]
        if not parts:
            raise DataValidationError("Missing search terms.")
        query = " ".join(parts + ([f"year:{year}"] if year else []))
        page = self.client.search(kind, query)
        result = _record(kind + "_search", dict(query=query, candidates=[]))
        for raw in page["items"]:
            try:
                item = metadata(kind, _obj(raw))
            except DataValidationError:
                result["quality_issues"].append("invalid_candidate")
                result["status"] = "partial_success"
                continue
            item["evidence"] = "candidate"
            if isrc and item["isrc"]:
                item["evidence"] = "exact_isrc" if isrc == item["isrc"] else "isrc_conflict"
            result["data"]["candidates"].append(item)
        return result
