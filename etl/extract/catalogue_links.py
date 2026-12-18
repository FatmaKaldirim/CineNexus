"""Optional Wikidata edges. Require P345 identity and an explicit property."""

from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

from etl.clients.wikidata_client import WikidataClient
from etl.config import Config
from etl.extract.imdb_catalogue import FILM, PERSON, text
from etl.utils.exceptions import DataValidationError
from etl.utils.file_utils import RawJSONStore
from etl.utils.wikidata_identifiers import from_uri

ROOT = Config.RAW_DATA_DIR / "wikidata"


def refresh(person_ids: list[str], attempts: dict) -> None:
    """Refresh only on explicit opt-in. Keep old files if WDQS fails or truncates."""
    store = RawJSONStore(ROOT)
    with WikidataClient() as client:
        try:
            for group in ("albums", "works", "directors"):
                if group == "directors":
                    if not person_ids:
                        continue
                    pages = [client.person_identifiers(person_ids[i:i+Config.WIKIDATA_BATCH_SIZE])
                             for i in range(0, len(person_ids), Config.WIKIDATA_BATCH_SIZE)]
                else:
                    pages = [client.catalogue_links(group)]
                if any(p["truncated"] or p["quality_issues"] for p in pages):
                    raise DataValidationError("Incomplete Wikidata catalogue response.")
                rows = [row for page in pages for row in page["rows"]]
                if not rows:
                    raise DataValidationError("Empty Wikidata catalogue response.")
                store.write_json(group + ".json", dict(data=rows, at=datetime.now(UTC).isoformat()),
                                 overwrite=True)
        finally:
            attempts["wikidata"] = client.stats["http_attempts"]


def _item(term: dict) -> str:
    if term.get("type") != "uri":
        raise DataValidationError("Expected Wikidata identity.")
    return from_uri(term["value"])


def _label(term: dict) -> str:
    if (term.get("type") != "literal" or term.get("xml:lang") != "en"
            or not text(term["value"])):
        raise DataValidationError("Invalid work title.")
    return term["value"].strip()


class Links:
    """Exclude conflicting movie aliases in both directions. Never match on title."""

    def __init__(self, root: Path = ROOT) -> None:
        store = RawJSONStore(root)
        self.issues = Counter()
        self.times = {}
        self.albums = defaultdict(dict)
        self.works = defaultdict(dict)
        self.authors = defaultdict(dict)
        self.films = {}
        self.people = {}
        forward, reverse = defaultdict(set), defaultdict(set)
        people, aliases = defaultdict(set), defaultdict(set)
        for group in ("albums", "works", "directors"):
            if not store.exists(group + ".json"):
                self.issues["absent_" + group] += 1
                continue
            page = store.read_json(group + ".json")
            self.times[group] = page["at"]
            for row in page["data"]:
                try:
                    item = _item(row["item"])
                    key = row["tt"]["value"]
                    if group == "directors" and PERSON.fullmatch(key):
                        people[key].add(item)
                        aliases[item].add(key)
                        continue
                    if not FILM.fullmatch(key) or group == "directors":
                        self.issues["other_identity"] += 1
                        continue
                    forward[key].add(item)
                    reverse[item].add(key)
                    target = _item(row["target"])
                    title = _label(row["label"])
                    if group == "albums":
                        self.albums[key][target] = title
                    else:
                        self.works[key][target] = title
                        if "author" in row:
                            self.authors[target][_item(row["author"])] = _label(row["writer"])
                except (DataValidationError, KeyError, TypeError, AttributeError):
                    self.issues["invalid_term"] += 1
        for key, values in forward.items():
            if len(values) == 1 and len(reverse[next(iter(values))]) == 1:
                self.films[key] = next(iter(values))
            else:
                self.albums.pop(key, None)
                self.works.pop(key, None)
                self.issues["ambiguous_movie"] += 1
        for key, values in people.items():
            if len(values) == 1 and len(aliases[next(iter(values))]) == 1:
                self.people[key] = next(iter(values))
            else:
                self.issues["ambiguous_person"] += 1
