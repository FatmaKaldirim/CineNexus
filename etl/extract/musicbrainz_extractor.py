"""Collect MusicBrainz candidates without merging editions or recordings."""

from datetime import UTC, datetime
from typing import Self

from etl.clients.musicbrainz_client import MusicBrainzClient, mbid
from etl.utils.exceptions import APIError


def _record(entity: str, identifier: str | None, data: dict) -> dict:
    return dict(source="musicbrainz", entity_type=entity, source_id=identifier,
                fetched_at=datetime.now(UTC).isoformat(), data=data,
                status="success", quality_issues=[], errors=[])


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
            result.update(status="partial_success" if rows else "failed", errors=[exc.error_code])
        return result

    def extract_entity(self, entity: str, identifier: str) -> dict:
        record = _record(entity, mbid(identifier), {})
        try:
            data = self.client.lookup(entity, identifier)
        except APIError as exc:
            record.update(status="failed", errors=[exc.error_code])
            return record
        record["data"] = data
        if not data.get("name" if entity == "artist" else "title"):
            record["quality_issues"].append("missing_name")
        if entity != "artist" and not data.get("artist-credit"):
            record["quality_issues"].append("missing_credit")
        if entity == "release" and not data.get("media"):
            record["quality_issues"].append("missing_media")
        return record

    def extract_release(self, identifier: str) -> dict:
        return self.extract_entity("release", identifier)
