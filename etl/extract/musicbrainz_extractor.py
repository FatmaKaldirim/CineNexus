"""Collect MusicBrainz candidates without merging editions or recordings."""

import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from datetime import UTC, date, datetime
from itertools import islice
from time import monotonic
from typing import Self
from uuid import uuid4

from etl.clients.musicbrainz_client import (
    ENTITIES,
    MusicBrainzClient,
    MusicBrainzResponseError,
    mbid,
    mbid_issue,
)
from etl.utils.exceptions import APIError, APIInvalidJSONError, DataValidationError

_MAX_BATCH_RECORDS = 500
_MAX_BATCH_INPUTS = 1000


def _record(entity: str, identifier: str | None, data: dict) -> dict:
    return dict(source="musicbrainz", entity_type=entity, source_id=identifier,
                fetched_at=datetime.now(UTC).isoformat(), data=data,
                status="success", quality_issues=[], errors=[])


def _error_quality(error: APIError) -> list[str]:
    if isinstance(error, MusicBrainzResponseError):
        return [error.quality_issue]
    if isinstance(error, APIInvalidJSONError):
        return ["invalid_json"]
    return []


def _check_text(value: object, field: str, issues: list[str]) -> None:
    if value is None or (isinstance(value, str) and not value.strip()):
        issues.append(f"missing_{field}")
    elif not isinstance(value, str):
        issues.append(f"invalid_{field}")


def _objects(
    value: object, field: str, issues: list[str]
) -> Iterator[dict]:
    if value is None or value == []:
        issues.append(f"missing_{field}")
    elif not isinstance(value, list):
        issues.append(f"invalid_{field}")
    else:
        for item in value:
            if isinstance(item, dict):
                yield item
            else:
                issues.append(f"invalid_{field}_entry")


def _check_id(value: object, field: str, issues: list[str]) -> None:
    issue = mbid_issue(value, field)
    if issue is not None:
        issues.append(issue)


def _reference(
    value: object, field: str, issues: list[str]
) -> dict | None:
    if value is None:
        issues.append(f"missing_{field}")
    elif not isinstance(value, dict):
        issues.append(f"invalid_{field}")
    else:
        _check_id(value.get("id"), f"{field}_mbid", issues)
        return value
    return None


def _check_credit(value: object, issues: list[str]) -> None:
    for credit in _objects(value, "credit", issues):
        _check_text(credit.get("name"), "credit_name", issues)
        artist = _reference(credit.get("artist"), "artist", issues)
        if artist is not None:
            _check_text(artist.get("name"), "artist_name", issues)
        if "joinphrase" in credit and not isinstance(credit["joinphrase"], str):
            issues.append("invalid_credit_joinphrase")


def _check_length(value: object, field: str, issues: list[str]) -> None:
    if value is None:
        issues.append(f"missing_{field}_length")
    elif type(value) is not int or value <= 0:
        issues.append(f"invalid_{field}_length")


def _check_release_date(value: object, issues: list[str]) -> None:
    if value is None or (isinstance(value, str) and value == ""):
        issues.append("missing_release_date")
        return
    match = (
        re.fullmatch(r"([0-9]{4})(?:-([0-9]{2})(?:-([0-9]{2}))?)?", value)
        if isinstance(value, str) else None
    )
    if match is None:
        issues.append("invalid_release_date")
        return
    year, month, day = match.groups()
    try:
        date(int(year), int(month or "1"), int(day or "1"))
    except ValueError:
        issues.append("invalid_release_date")
        return
    if month is None:
        issues.append("release_date_year_precision")
    elif day is None:
        issues.append("release_date_month_precision")


def _check_media(value: object, issues: list[str]) -> None:
    for medium in _objects(value, "media", issues):
        _check_text(medium.get("format"), "media_format", issues)
        for track in _objects(medium.get("tracks"), "tracks", issues):
            _check_id(track.get("id"), "track_mbid", issues)
            _check_text(track.get("title"), "track_title", issues)
            _check_text(track.get("number"), "track_number", issues)
            _check_length(track.get("length"), "track", issues)
            if "artist-credit" in track:
                _check_credit(track["artist-credit"], issues)
            recording = _reference(track.get("recording"), "recording", issues)
            if recording is not None:
                _check_text(recording.get("title"), "recording_title", issues)
                _check_length(recording.get("length"), "recording", issues)


def _detail_quality(entity: str, data: dict) -> list[str]:
    issues: list[str] = []
    _check_text(data.get("name" if entity == "artist" else "title"), "name", issues)
    if entity == "artist":
        return issues

    _check_credit(data.get("artist-credit"), issues)
    date_field = "date" if entity == "release" else "first-release-date"
    _check_release_date(data.get(date_field), issues)
    if entity == "release":
        group = _reference(data.get("release-group"), "release_group", issues)
        if group is not None:
            _check_text(group.get("title"), "release_group_title", issues)
        _check_media(data.get("media"), issues)
    else:
        for release in _objects(data.get("releases"), "releases", issues):
            _check_id(release.get("id"), "release_mbid", issues)
            _check_text(release.get("title"), "release_title", issues)
        if entity == "recording":
            _check_length(data.get("length"), "recording", issues)
    return list(dict.fromkeys(issues))


class MusicBrainzExtractor:
    def __init__(self, client: MusicBrainzClient | None = None) -> None:
        self._owned = client is None
        self.client = MusicBrainzClient() if client is None else client

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args) -> None:
        if self._owned:
            self.client.close()

    def extract_candidates(self, entity: str, text: str, *, artist: str | None = None,
                           maximum: int = 10) -> dict:
        rows = []
        result = _record(entity + "_search", None, dict(candidates=rows))
        result.update(query=text, artist=artist, requested_limit=maximum)
        try:
            for row in self.client.iter_results(entity, text, artist=artist, maximum=maximum):
                rows.append(row)
        except APIError as exc:
            result.update(
                status="partial_success" if rows else "failed",
                errors=[exc.error_code],
                quality_issues=_error_quality(exc),
            )
        return result

    def extract_entity(self, entity: str, identifier: str) -> dict:
        record = _record(entity, mbid(identifier), {})
        try:
            data = self.client.lookup(entity, identifier)
        except APIError as exc:
            record.update(
                status="failed",
                errors=[exc.error_code],
                quality_issues=_error_quality(exc),
            )
            return record
        record.update(data=data, quality_issues=_detail_quality(entity, data))
        return record

    def extract_release(self, identifier: str) -> dict:
        """Collect one release with its details."""
        return self.extract_entity("release", identifier)

    def extract_entities(
        self, entity: str, identifiers: Iterable[object], *,
        maximum: int = 100, max_http_attempts: int | None = None,
    ) -> dict:
        """Collect unique MBIDs in input order using one bounded request budget."""
        if entity not in ENTITIES:
            raise DataValidationError("Unknown MusicBrainz entity.")
        if type(maximum) is not int or not 1 <= maximum <= _MAX_BATCH_RECORDS:
            raise DataValidationError("Invalid MusicBrainz record limit.")
        if isinstance(identifiers, (str, bytes, bytearray, Mapping)):
            raise DataValidationError("Expected an iterable of MusicBrainz IDs.")
        try:
            inputs = iter(identifiers)
        except TypeError:
            raise DataValidationError("Expected an iterable of MusicBrainz IDs.") from None

        run_id = uuid4().hex
        started_at = datetime.now(UTC)
        started = monotonic()
        with self.client.request_budget(max_http_attempts):
            before = self.client.stats.copy()
            records, duplicates, reason = self._collect_entities(entity, inputs, maximum)
            usage = self.client.stats - before

        counts = Counter(record["status"] for record in records)
        status = "success"
        if counts["failed"] or reason is not None:
            status = "partial_success" if counts["success"] else "failed"
        summary = {
            "source": "musicbrainz",
            "entity_type": entity,
            "run_id": run_id,
            "started_at": started_at.isoformat(),
            "finished_at": datetime.now(UTC).isoformat(),
            "duration_seconds": monotonic() - started,
            "status": status,
            "processed_records": len(records),
            "successful_records": counts["success"],
            "failed_records": counts["failed"],
            "duplicates_skipped": duplicates,
            "invalid_mbids": sum("invalid_input" in record["errors"] for record in records),
            "http_attempts": usage["attempts"],
            "retry_count": usage["retries"],
            "quality_issues": dict(Counter(
                issue for record in records for issue in record["quality_issues"]
            )),
            "truncated": reason is not None,
            "stop_reason": reason,
        }
        return {"records": records, "summary": summary}

    def _collect_entities(
        self, entity: str, inputs: Iterator[object], maximum: int
    ) -> tuple[list[dict], int, str | None]:
        records: list[dict] = []
        seen: set[str] = set()
        duplicates = 0
        for position, value in enumerate(islice(inputs, _MAX_BATCH_INPUTS + 1), 1):
            if position > _MAX_BATCH_INPUTS:
                return records, duplicates, "input_limit"
            try:
                identifier = mbid(value)
            except DataValidationError:
                identifier = None

            if identifier in seen:
                duplicates += 1
                continue
            if len(records) >= maximum:
                return records, duplicates, "record_limit"

            if identifier is None:
                record = _record(entity, None, {})
                record.update(
                    status="failed",
                    errors=["invalid_input"],
                    quality_issues=[mbid_issue(value)],
                )
            else:
                reason = self.client.stop_reason
                if reason is not None:
                    return records, duplicates, reason
                seen.add(identifier)
                record = self.extract_entity(entity, identifier)

            record["input_position"] = position
            records.append(record)

        return records, duplicates, None
