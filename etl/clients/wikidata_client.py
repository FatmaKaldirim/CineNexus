"""Bounded read-only WDQS queries. Callers cannot supply SPARQL text."""

import logging
import re
from collections import Counter
from collections.abc import Callable
from functools import lru_cache
from threading import RLock

from requests import PreparedRequest, Response, Session

from etl.clients.base_client import BaseClient
from etl.config import Config
from etl.utils.exceptions import (
    APIError, APIResponseError, ConfigurationError, DataValidationError,
)
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy
from etl.utils.wikidata_identifiers import (
    STANDARD, checked, from_uri, limit, properties, qid,
)


@lru_cache(maxsize=1)
def _shared(rate: float) -> RateLimiter:
    return RateLimiter(requests_per_second=rate)


def _omit_query(record: logging.LogRecord) -> bool:
    return "/sparql?" not in record.getMessage()


def languages(value: str | None) -> tuple[str, ...]:
    raw = Config.WIKIDATA_DEFAULT_LANGUAGES if value is None else value
    return tuple(dict.fromkeys(checked(raw, r"[a-z]{2,3}(?:,[a-z]{2,3}){0,4}").split(",")))


def _items(ids: list[str]) -> str:
    if not isinstance(ids, (list, tuple)):
        raise DataValidationError("Expected QID sequence.")
    limit(len(ids), Config.WIKIDATA_BATCH_SIZE)
    return "VALUES ?item { " + " ".join(dict.fromkeys("wd:" + qid(i) for i in ids)) + " }"


def _term(term: object) -> bool:
    return (isinstance(term, dict) and term.get("type") in
            ("uri", "literal", "typed-literal", "bnode")
            and isinstance(term.get("value"), str)
            and all(isinstance(term.get(k, ""), str) for k in ("xml:lang", "datatype")))


def _parse(obj: object, required: tuple[str, ...], cap: int) -> dict:
    """Keep RDF term metadata and isolate malformed rows."""
    if (not isinstance(obj, dict) or not isinstance(obj.get("head"), dict)
            or not isinstance(obj.get("results"), dict)):
        raise APIResponseError("Invalid SELECT response.")
    names = obj["head"].get("vars")
    rows = obj["results"].get("bindings")
    if (not isinstance(names, list) or not all(isinstance(n, str) for n in names)
            or not set(required).issubset(names) or not isinstance(rows, list)):
        raise APIResponseError("Invalid SELECT schema.")
    valid, issues = [], []
    for row in rows[:cap]:
        try:
            if (not isinstance(row, dict) or not set(required).issubset(row)
                    or any(k not in names or not _term(v) for k, v in row.items())
                    or row["item"]["type"] != "uri"):
                raise DataValidationError("Invalid binding.")
            from_uri(row["item"]["value"])
            if "label" in row:
                if row["label"]["type"] != "literal":
                    raise DataValidationError("Expected a label literal.")
                checked(row["label"].get("xml:lang"), "[a-z]{2,3}")
            if any(row[k]["type"] != "uri" for k in ("rank", "statement", "ref")
                   if k in row):
                raise DataValidationError("Expected a statement IRI.")
            if "prop" in row:
                properties((row["prop"]["value"],))
        except DataValidationError:
            issues.append("invalid_binding")
        else:
            valid.append(row)
    return dict(rows=valid, quality_issues=issues, truncated=len(rows) > cap)


class WikidataClient(BaseClient):
    """One client shares a hard transport budget across all query types."""

    def __init__(self, *, session: Session | None = None,
                 rate_limiter: RateLimiter | None = None,
                 retry_policy: RetryPolicy | None = None,
                 max_http_attempts: int | None = None) -> None:
        Config.validate_wikidata()
        self._agent = Config.WIKIDATA_USER_AGENT
        if not re.search(r"\((?:https://[^\s@()]+|[^@\s()]+@[^@\s()]+)\)", self._agent):
            raise ConfigurationError("Wikidata needs a project contact in User-Agent.")
        cap = Config.WIKIDATA_MAX_HTTP_ATTEMPTS_PER_RUN
        self.limit = cap if max_http_attempts is None else limit(max_http_attempts, cap)
        self.stats = Counter()
        self.retry_after = None
        self.stopped = None
        self._lock = RLock()
        logging.getLogger("urllib3.connectionpool").addFilter(_omit_query)
        super().__init__(Config.WIKIDATA_SPARQL_URL, session=session,
                         auth=self._public, source_name="Wikidata",
                         retry_policy=retry_policy, rate_limiter=rate_limiter or
                         _shared(Config.WIKIDATA_REQUESTS_PER_SECOND))

    def _public(self, req: PreparedRequest) -> PreparedRequest:
        req.headers.clear()
        req.headers.update({"User-Agent": self._agent,
                            "Accept": "application/sparql-results+json"})
        return req

    def request(self, *args, **kwargs) -> Response:
        raise ConfigurationError("Use a Wikidata query template.")

    def _send_once(self, send: Callable[[], Response], method: str, endpoint: str) -> Response:
        if self.stats["http_attempts"] >= self.limit:
            self.stopped = "budget"
            raise APIError(error_code="budget")
        self.stats["http_attempts"] += 1
        try:
            response = super()._send_once(send, method, endpoint)
        except APIError as exc:
            code = exc.status_code
            if exc.retry_after is not None:
                self.retry_after = exc.retry_after
            self.stats["transport_errors" if code is None else "http_failed"] += 1
            if code in (401, 403, 408, 429, 503, 504) or code is None:
                self.stopped = "access" if code in (401, 403) else "service_unavailable"
            if (self.stopped or code in (408, 500, 504)
                    or self.stats["http_attempts"] >= self.limit):
                exc.retryable = False
            raise
        self.stats["http_success"] += 1
        return response

    def _select(self, columns: str, body: str, required: tuple[str, ...],
                cap: int, order: str | None = "?item") -> dict:
        sort = f" ORDER BY {order}" if order else ""
        query = f"SELECT {columns} WHERE {{ {body} }}{sort} LIMIT {cap + 1}"
        if (self.base_url != "https://query.wikidata.org/sparql" or self.session.params
                or len(query) > 4000):
            raise ConfigurationError("Invalid WDQS request.")
        with self._lock:
            before = self.stats["http_attempts"]
            if self.stopped or before >= self.limit:
                self.stopped = self.stopped or "budget"
                raise APIError(error_code=self.stopped)
            try:
                response = super().request("GET", "", params={"query": query, "format": "json"},
                                           timeout=65 if order is None else self.timeout)
                result = _parse(self.parse_json(response), required, cap)
            except APIError as exc:
                if exc.status_code == 502 or getattr(exc, "deferred", False):
                    self.stopped = "service_unavailable"
                raise
            finally:
                self.stats["retry_count"] += max(0, self.stats["http_attempts"] - before - 1)
            self.logger.info("WDQS rows=%d truncated=%s", len(result["rows"]), result["truncated"])
            return result

    def _lookup(self, pattern: str, maximum: int | None) -> dict:
        cap = Config.WIKIDATA_MAX_RESULTS
        return self._select("DISTINCT ?item", pattern, ("item",),
                            cap if maximum is None else limit(maximum, cap))

    def find_by_imdb_id(self, imdb_id: str, maximum: int | None = None) -> dict:
        value = checked(imdb_id, "tt[0-9]{7,12}")
        return self._lookup(f'?item wdt:P345 "{value}" .', maximum)

    def find_by_tmdb_movie_id(self, tmdb_id: int, maximum: int | None = None) -> dict:
        value = limit(tmdb_id, 10**15 - 1)
        return self._lookup(f'?item wdt:P4947 "{value}" .', maximum)

    def get_based_on(self, item: str, maximum: int | None = None) -> dict:
        return self._lookup(f"wd:{qid(item)} wdt:P144 ?item .", maximum)

    def get_adaptations(self, work_qid: str, maximum: int | None = None) -> dict:
        return self._lookup(f"?item wdt:P144 wd:{qid(work_qid)} .", maximum)

    def get_labels(self, ids: list[str], language_order: str | None = None) -> dict:
        langs = languages(language_order)
        choices = ", ".join(f'"{lang}"' for lang in langs)
        body = f"{_items(ids)} ?item rdfs:label ?label . FILTER(LANG(?label) IN ({choices}))"
        return self._select("?item ?label", body, ("item", "label"),
                            len(ids) * len(langs), "?item ?label")

    def get_entities(self, ids: list[str], props: tuple = STANDARD) -> dict:
        """Select truthy direct values, without joining independent properties."""
        pairs = " ".join(f'(wdt:{p} "{p}")' for p in properties(props))
        body = f"{_items(ids)} VALUES (?predicate ?prop) {{ {pairs} }} ?item ?predicate ?value ."
        return self._select("?item ?prop ?value", body, ("item", "prop", "value"),
                            Config.WIKIDATA_MAX_RESULTS, "?item ?prop ?value")

    def get_entity(self, item: str, props: tuple = STANDARD) -> dict:
        return self.get_entities([item], props)

    def get_statements(self, ids: list[str], props: tuple) -> dict:
        """Preserve rank, statement identity, typed value nodes and provenance."""
        pairs = " ".join(f'(p:{p} ps:{p} psv:{p} "{p}")' for p in properties(props))
        body = _items(ids) + " VALUES (?claim ?main ?node ?prop) { " + pairs + """ }
        ?item ?claim ?statement . ?statement wikibase:rank ?rank .
        OPTIONAL { ?statement ?main ?value }
        OPTIONAL { ?statement ?node ?v .
          { ?v wikibase:timePrecision ?precision ; wikibase:timeCalendarModel ?calendar }
          UNION { ?v wikibase:quantityUnit ?unit .
            OPTIONAL { ?v wikibase:quantityLowerBound ?lower }
            OPTIONAL { ?v wikibase:quantityUpperBound ?upper } } }
        OPTIONAL {
          { ?statement pq:P585 ?point } UNION { ?statement pq:P17 ?country }
          UNION { ?statement pq:P1545 ?ordinal } UNION { ?statement prov:wasDerivedFrom ?ref }
        }"""
        return self._select(
            "?item ?prop ?statement ?rank ?value ?precision ?calendar ?unit "
            "?lower ?upper ?point ?country ?ordinal ?ref", body,
            ("item", "prop", "statement", "rank"), Config.WIKIDATA_MAX_RESULTS,
            "?item ?prop ?statement ?ref ?point ?country ?ordinal",
        )

    def catalogue_links(self, group: str) -> dict:
        """Fetch bounded, unsorted CC0 edges. Never interpolate a user query."""
        columns = "?item ?tt ?target ?label"
        if group == "albums":
            body = "?item wdt:P406 ?target ."
        elif group == "works":
            body = "?item wdt:P144 ?target . ?target wdt:P31 wd:Q7725634 ."
        else:
            raise DataValidationError("Unknown relationship.")
        body += ' ?item wdt:P345 ?tt . ?target rdfs:label ?label . FILTER(LANG(?label)="en")'
        if group == "works":
            columns += " ?author ?writer"
            body += (' OPTIONAL { ?target wdt:P50 ?author . ?author rdfs:label ?writer .'
                     ' FILTER(LANG(?writer)="en") }')
        return self._select(columns, body, ("item", "tt", "target", "label"), 18000, None)

    def person_identifiers(self, ids: list[str]) -> dict:
        return self._select("?item ?tt", _items(ids) + " ?item wdt:P345 ?tt .",
                            ("item", "tt"), len(ids) * 2)
