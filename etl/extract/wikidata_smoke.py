"""Small opt-in WDQS check. Return selected metadata only."""

from etl.clients.wikidata_client import WikidataClient
from etl.config import Config
from etl.extract.wikidata_extractor import WikidataExtractor
from etl.utils.exceptions import ConfigurationError, DataValidationError
from etl.utils.wikidata_identifiers import ENTITY, from_uri


def _compact(record: dict) -> dict:
    data = record["data"]
    values = {prop: [term["value"].removeprefix(ENTITY) for term in terms]
              for prop, terms in data["claims"].items()}
    dates = [(s.get("value", {}).get("value"), s.get("precision", {}).get("value"))
             for s in data["statements"].values() if s["prop"]["value"] == "P577"]
    return dict(item=record["source_id"], labels=data["labels"], claims=values,
                dates=dates, status=record["status"], errors=record["errors"],
                issues=record["quality_issues"], truncated=record["truncated"])


def _checks(extractor: WikidataExtractor, report: dict) -> None:
    search = extractor.extract_by_imdb_id("tt1160419", maximum=5)
    candidates = search["data"]["candidates"]
    report.update(candidates=candidates, errors=search["errors"])
    if not candidates or search["status"] != "success":
        return
    films = extractor.extract_entities(candidates, profile="standard")
    report["films"] = [_compact(r) for r in films["records"]]
    if len(candidates) != 1:
        return
    film = films["records"][0]
    report["envelope"] = (film["source"] == "wikidata" and film["source_id"] == candidates[0]
                          and bool(film["fetched_at"]) and film["endpoint_category"] == "wdqs")
    try:
        targets = [from_uri(term["value"]) for term in film["data"]["claims"].get("P144", [])]
    except DataValidationError:
        return
    if not targets or extractor.client.stopped:
        return
    targets = targets[:min(Config.WIKIDATA_BATCH_SIZE, 3)]
    works = extractor.extract_entities(
        targets, profile="custom",
        props=("P31", "P50", "P577", "P648", "P675", "P212", "P957", "P345", "P4947"),
    )
    report["targets"] = [_compact(r) for r in works["records"]]
    if len(targets) == 1 and not extractor.client.stopped:
        reverse = extractor.extract_adaptations(targets[0], maximum=10)
        report.update(reverse=reverse["data"]["candidates"],
                      reverse_truncated=reverse["truncated"], reverse_errors=reverse["errors"])
    if (report["envelope"] and film["status"] == "success"
            and works["summary"]["status"] == "success" and not report.get("reverse_errors")):
        report["status"] = "success"


def run_live_smoke() -> dict:
    if not Config.WIKIDATA_LIVE_TEST_ENABLED:
        raise ConfigurationError("WDQS verification disabled.")
    cap = min(10, Config.WIKIDATA_LIVE_TEST_MAX_REQUESTS, Config.WIKIDATA_MAX_HTTP_ATTEMPTS_PER_RUN)
    report = dict(status="incomplete", limit=cap)
    with WikidataClient(max_http_attempts=cap) as client:
        _checks(WikidataExtractor(client), report)
        report.update(client.stats)
        report["stop_reason"] = client.stopped
    return report
