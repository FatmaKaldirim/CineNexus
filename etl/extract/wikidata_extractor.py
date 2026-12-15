"""Source-level Wikidata extraction with bounded, non-recursive joins."""

from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime
from itertools import islice
from time import monotonic
from typing import Self
from uuid import uuid4

from etl.clients.wikidata_client import WikidataClient, languages
from etl.config import Config
from etl.utils.exceptions import APIError, DataValidationError
from etl.utils.logger import get_logger
from etl.utils.wikidata_identifiers import (
    BASIC, FULL, STANDARD, from_uri, limit, properties, qid,
)

PROFILES = {"basic": BASIC, "standard": STANDARD, "full": FULL}
ITEM_PROPERTIES = ("P31", "P144", "P57", "P161", "P86", "P58", "P50", "P136", "P166", "P1411")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _selection(profile: str, props: tuple | None) -> tuple:
    if profile == "custom":
        return properties(props)
    if props is not None or not isinstance(profile, str) or profile not in PROFILES:
        raise DataValidationError("Invalid Wikidata extraction profile.")
    return PROFILES[profile]


def _record(item: str | None, profile: str, langs: tuple, props: tuple) -> dict:
    return dict(source="wikidata", source_id=item, entity_type="item", fetched_at=_now(),
                extraction_profile=profile, endpoint_category="wdqs", query_type="entity",
                requested_languages=langs, requested_properties=props,
                requested_limits={"rows_per_query": Config.WIKIDATA_MAX_RESULTS},
                status="success", truncated=False, quality_issues=[], errors=[],
                data={"labels": {}, "claims": {}, "statements": {}})


def _merge(record: dict, row: dict) -> None:
    data = record["data"]
    if "label" in row:
        label = row["label"]
        lang = label["xml:lang"]
        if (lang in record["requested_languages"] and label["value"].strip()
                and label["value"] != record["source_id"]):
            data["labels"][lang] = label["value"]
        return
    prop = row["prop"]["value"]
    issues = record["quality_issues"]
    if prop not in record["requested_properties"]:
        issues.append("unexpected_property")
        return
    value = row.get("value")
    if value and prop in ITEM_PROPERTIES:
        try:
            if value["type"] != "uri":
                raise DataValidationError("Expected item.")
            from_uri(value["value"])
        except DataValidationError:
            issues.append("unexpected_entity_value")
    if "statement" not in row:
        values = data["claims"].setdefault(prop, [])
        if value not in values:
            values.append(value)
        if prop in BASIC[1:] and len(values) > 1:
            issues.append("multiple_external_ids")
        return
    statement = data["statements"].setdefault(row["statement"]["value"], {})
    for name, term in row.items():
        if name in ("point", "country", "ordinal", "ref"):
            values = statement.setdefault(name, [])
            if term not in values:
                values.append(term)
        elif name not in ("statement", "item"):
            statement[name] = term
    if value is None or value["type"] == "bnode":
        issues.append("unresolved_statement_value")
    if prop in ("P2130", "P2142") and "unit" not in row:
        issues.append("missing_unit")
    if prop == "P577" and row.get("precision", {}).get("value") != "11":
        issues.append("check_date_precision")


def _finish(record: dict) -> None:
    data = record["data"]
    labels = data["labels"]
    lang = next((k for k in record["requested_languages"] if k in labels), None)
    data.update(label=labels.get(lang), label_language=lang,
                display_label=labels.get(lang, record["source_id"]))
    if not lang:
        record["quality_issues"].append("missing_label")
    found = bool(labels or data["claims"] or data["statements"])
    if not found:
        record["quality_issues"].append("no_selected_data")
    if record["errors"] or record["truncated"]:
        record["status"] = "partial_success" if found else "failed"
    record["quality_issues"] = list(dict.fromkeys(record["quality_issues"]))


class WikidataExtractor:
    """One extraction uses one profile and a local, QID-indexed result map."""

    def __init__(self, client: WikidataClient | None = None) -> None:
        self._owned = client is None
        self.client = WikidataClient() if client is None else client

    def __enter__(self) -> Self:
        return self

    def close(self) -> None:
        if self._owned:
            self.client.close()

    def __exit__(self, *args) -> None:
        self.close()

    def _chunk(self, records: dict, profile: str, props: tuple, language_order: str) -> None:
        ids = list(records)
        tasks = [(self.client.get_labels, language_order), (self.client.get_entities, props)]
        if profile in ("full", "custom"):
            tasks.append((self.client.get_statements, props))
        for method, arg in tasks:
            try:
                page = method(ids, arg)
            except APIError as exc:
                for record in records.values():
                    record["errors"].append(exc.error_code)
                    record["truncated"] = True
                if self.client.stopped or self.client.stats["http_attempts"] >= self.client.limit:
                    break
                continue
            for row in page["rows"]:
                item = from_uri(row["item"]["value"])
                if item in records:
                    _merge(records[item], row)
                else:
                    page["quality_issues"].append("unexpected_item")
            for record in records.values():
                record["truncated"] |= page["truncated"]
                record["quality_issues"].extend(page["quality_issues"])
                if page["quality_issues"]:
                    record["errors"].append("incomplete_bindings")
        for record in records.values():
            _finish(record)

    def extract_entities(self, qids: Iterable[str], max_entities: int = 100, *,
                         profile: str = Config.WIKIDATA_DEFAULT_EXTRACTION_PROFILE,
                         props: tuple | None = None, language_order: str | None = None) -> dict:
        """Bound input consumption, deduplicate IDs, retain completed chunks."""
        started, start = _now(), monotonic()
        before = self.client.stats.copy()
        limit(max_entities, 1000)
        if isinstance(qids, (str, bytes)):
            raise DataValidationError("Expected a collection of QIDs.")
        selected, langs = _selection(profile, props), languages(language_order)
        inputs = list(islice(qids, max_entities + 1))
        reason = "input_limit" if len(inputs) > max_entities else None
        records, invalid, duplicates = {}, [], 0
        for position, item in enumerate(inputs[:max_entities], 1):
            try:
                key = qid(item)
            except DataValidationError:
                row = _record(None, profile, langs, selected)
                row.update(status="failed", errors=["invalid_qid"], input_position=position)
                invalid.append(row)
                continue
            if key in records:
                duplicates += 1
            else:
                records[key] = _record(key, profile, langs, selected)
                records[key]["input_position"] = position
        ids, size = list(records), Config.WIKIDATA_BATCH_SIZE
        for index in range(0, len(ids), size):
            chunk = {key: records[key] for key in ids[index:index + size]}
            if self.client.stopped or self.client.stats["http_attempts"] >= self.client.limit:
                reason = self.client.stopped or "budget"
                for record in chunk.values():
                    record.update(status="failed", errors=[reason], truncated=True)
                continue
            self._chunk(chunk, profile, selected, ",".join(langs))
            if self.client.stopped:
                reason = self.client.stopped
            elif (self.client.stats["http_attempts"] >= self.client.limit
                  and any(r["truncated"] and r["errors"] for r in chunk.values())):
                reason = "budget"
        rows = sorted([*records.values(), *invalid], key=lambda r: r["input_position"])
        counts = Counter(r["status"] for r in rows)
        status = "success"
        if reason or counts["failed"] or counts["partial_success"]:
            status = "failed" if counts["failed"] == len(rows) else "partial_success"
        stats = self.client.stats - before
        summary = dict(
            source="wikidata", run_id=uuid4().hex, started_at=started, finished_at=_now(),
            duration_seconds=monotonic() - start, requested_records=min(len(inputs), max_entities),
            processed_records=len(rows), unique_qids=len(ids), duplicates=duplicates,
            successful_records=counts["success"], failed_records=counts["failed"],
            partial_records=counts["partial_success"], status=status, stop_reason=reason,
            truncated=bool(reason) or any(r["truncated"] for r in rows),
            relationships=sum(len(r["data"]["claims"].get("P144", [])) for r in rows),
            retry_after_seconds=self.client.retry_after,
            remaining_attempts=self.client.limit - self.client.stats["http_attempts"],
            errors=dict(Counter(e for r in rows for e in r["errors"])),
            quality_issues=dict(Counter(e for r in rows for e in r["quality_issues"])),
        )
        for key in ("http_attempts", "retry_count", "http_failed", "http_success", "transport_errors"):
            summary[key] = stats[key]
        get_logger(__name__).info(
            "WDQS profile=%s status=%s records=%d attempts=%d duration=%.3f stop=%s",
            profile, status, len(rows), stats["http_attempts"], summary["duration_seconds"], reason,
        )
        return dict(records=rows, summary=summary)

    def extract_entity(self, item: str, **options) -> dict:
        return self.extract_entities([qid(item)], **options)["records"][0]

    def extract_movie(self, item: str, **options) -> dict:
        return self.extract_entity(item, **options)

    def extract_book(self, item: str, **options) -> dict:
        return self.extract_entity(item, **options)

    def _lookup(self, kind: str, value: str | int, maximum: int | None) -> dict:
        methods = {"P345": self.client.find_by_imdb_id, "P4947": self.client.find_by_tmdb_movie_id,
                   "P144": self.client.get_based_on, "inverse_P144": self.client.get_adaptations}
        result = _record(None, "basic", (), ())
        result.update(entity_type="search", query_type=kind, query_value=value,
                      data={"candidates": []}, requested_limits={"rows": maximum or Config.WIKIDATA_MAX_RESULTS})
        try:
            page = methods[kind](value, maximum)
        except APIError as exc:
            result.update(status="failed", errors=[exc.error_code], truncated=True)
            return result
        candidates = list(dict.fromkeys(from_uri(r["item"]["value"]) for r in page["rows"]))
        result["data"]["candidates"] = candidates
        result.update(truncated=page["truncated"], quality_issues=page["quality_issues"])
        if result["truncated"] or result["quality_issues"]:
            result["status"] = "partial_success" if candidates else "failed"
        return result

    def extract_by_imdb_id(self, imdb_id: str, maximum: int | None = None) -> dict:
        return self._lookup("P345", imdb_id, maximum)

    def extract_by_tmdb_movie_id(self, tmdb_id: int, maximum: int | None = None) -> dict:
        return self._lookup("P4947", tmdb_id, maximum)

    def extract_based_on(self, item: str, maximum: int | None = None) -> dict:
        return self._lookup("P144", item, maximum)

    def extract_adaptations(self, work_qid: str, maximum: int | None = None) -> dict:
        return self._lookup("inverse_P144", work_qid, maximum)
