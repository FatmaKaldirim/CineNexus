"""Read-only preflight checks for the 4.5–4.9 in-memory catalogue."""

from collections import Counter
from datetime import UTC, date, datetime
from numbers import Integral, Real
from typing import Any

import numpy as np
import pandas as pd

from etl.clients.tmdb_client import is_tmdb_id
from etl.transform.matching import STATUSES, TRUSTED, records, title_id
from etl.transform.normalization import country
from etl.transform.provider_matching import OPTIONS


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _object(value: object) -> dict:
    return value if isinstance(value, dict) else {}


class _Audit:
    """Keep row positions in memory. Never copy field values into diagnostics."""

    def __init__(self) -> None:
        self.findings = []
        self.first = {}
        self.rows = set()
        self.metrics = {}
        self.movies = {}
        self.here = ("catalogue", 0)

    def flag(self, code: str, level: str = "error") -> None:
        section, index = self.here
        self.findings.append(dict(section=section, index=index, code=code, severity=level))

    def scan(self, section: str, rows: Any):
        for index, row in enumerate(rows):
            self.here = section, index
            self.rows.add(self.here)
            if isinstance(row, dict):
                yield row
            else:
                self.flag("invalid_record")

    def unique(self, name: str, *parts: object) -> None:
        if not all(_text(x) or is_tmdb_id(x) for x in parts):
            self.flag("invalid_" + name)
            return
        key = name, parts
        prior = self.first.setdefault(key, self.here)
        if prior != self.here:
            current = self.here
            self.here = prior
            self.flag("duplicate_" + name)
            self.here = current
            self.flag("duplicate_" + name)

    def catalogue(self, rows: list) -> None:
        """Validate normalized values, both identities and source evidence."""
        if not rows:
            self.flag("empty_catalogue", "critical")
        for row in self.scan("movies", rows):
            if not _text(row.get("title")):
                self.flag("invalid_title")
            for field in ("adult", "original_title", "original_language"):
                value = row.get(field)
                if value is not None and not (type(value) is bool if field == "adult" else _text(value)):
                    self.flag("invalid_" + field)
            for field in ("release_year", "runtime_minutes", "budget", "revenue",
                          "tmdb_vote_count", "imdb_vote_count", "tmdb_rating", "imdb_rating"):
                value = row.get(field)
                if value is None:
                    continue
                rating = field.endswith("_rating")
                low, high = (0, 10 if rating else 2**63 - 1)
                if field == "release_year":
                    low, high = 1, 9999
                if field == "runtime_minutes":
                    low = 1
                if (isinstance(value, bool) or not isinstance(value, Real if rating else Integral)
                        or not low <= value <= high):
                    self.flag("invalid_" + field)
                elif field in ("runtime_minutes", "budget", "revenue"):
                    self.metrics.setdefault(field, {})[self.here[1]] = value
            stamp = row.get("release_date")
            if stamp is not None:
                try:
                    parsed = date.fromisoformat(stamp)
                    if parsed.isoformat() != stamp:
                        raise ValueError
                    if row.get("release_year") not in (None, parsed.year):
                        self.flag("year_mismatch")
                except (TypeError, ValueError):
                    self.flag("invalid_release_date")
            mid, iid = row.get("tmdb_id"), row.get("imdb_id")
            self.unique("movie_id", row.get("movie_id"))
            if mid is not None:
                self.unique("tmdb_id", mid)
                if is_tmdb_id(mid):
                    self.movies[mid] = iid
                else:
                    self.flag("invalid_tmdb_id")
            if iid is not None:
                self.unique("imdb_id", iid)
                if not title_id(iid):
                    self.flag("invalid_imdb_id")
            expected = f"film:tmdb:{mid}" if mid is not None else f"film:imdb:{iid}"
            if (mid is None and iid is None) or row.get("movie_id") != expected:
                self.flag("identity_mismatch")
            sources = _object(row.get("sources"))
            left, right = _object(sources.get("tmdb")), _object(sources.get("imdb"))
            match = _object(row.get("match"))
            status = match.get("status")
            if not _text(status) or status not in STATUSES:
                self.flag("invalid_match")
            elif status in TRUSTED:
                if (not is_tmdb_id(mid) or not title_id(iid) or match.get("tmdb_id") != mid
                        or match.get("imdb_id") != iid or not left or not right
                        or iid not in _object(match.get("evidence")).values()):
                    self.flag("unproven_match")
            elif mid is not None and (right or row.get("imdb_rating") is not None
                                      or row.get("imdb_vote_count") is not None):
                self.flag("unverified_join")
            elif mid is not None or status != "unmatched_imdb":
                self.flag("unresolved_match", "warning")
            if (left.get("id", left.get("tmdb_id")) != mid
                    or left.get("tmdb_id", mid) != mid
                    or _object(left.get("external_ids")).get("id", mid) != mid
                    or (right and right.get("tconst", right.get("imdb_id")) != iid)
                    or (right and right.get("imdb_id", iid) != iid)
                    or (mid is None and not right)
                    or any(v and v != iid for v in (
                        left.get("imdb_id"), _object(left.get("external_ids")).get("imdb_id")))):
                self.flag("source_mismatch")
            if row.get("conflicts") or any(_object(row.get("issues")).values()):
                self.flag("source_review", "warning")

    def reference(self, key: object, index: dict, label: str) -> None:
        if not (_text(key) or is_tmdb_id(key)) or key not in index:
            self.flag("orphan_" + label)

    def film(self, row: dict, field: str = "tmdb_id") -> None:
        mid = row.get(field)
        if not is_tmdb_id(mid) or mid not in self.movies:
            self.flag("orphan_movie")
        elif field != "movie" and row.get("movie_id") != f"film:tmdb:{mid}":
            self.flag("wrong_movie_key")
        elif row.get("imdb_id") is not None and row["imdb_id"] != self.movies[mid]:
            self.flag("wrong_imdb_key")

    def people(self, graph: dict) -> None:
        for row in self.scan("relationships", graph["relationships"]):
            self.film(row, "tmdb_movie_id")
            self.unique("credit", row.get("relationship_id"))
            pid = row.get("tmdb_person_id")
            self.reference(pid, graph["people"], "person")
            if not is_tmdb_id(pid) or row.get("person_id") != f"person:tmdb:{pid}":
                self.flag("wrong_person_key")
            section = row.get("credit_type")
            director = row.get("job") == "Director" and row.get("department") == "Directing"
            expected = "cast" if section == "cast" else ("director" if director else "crew")
            if (section not in ("cast", "crew") or row.get("role") != expected
                    or (section == "crew" and not _text(row.get("job")))):
                self.flag("invalid_role")

    def books(self, graph: dict) -> None:
        for row in self.scan("adaptations", graph["adaptations"]):
            self.film(row)
            work = row.get("work_id")
            self.unique("adaptation", row.get("tmdb_id"), work)
            self.reference(work, graph["works"], "work")
            proof = row.get("evidence")
            if (row.get("status") != "verified_adaptation" or row.get("relationship") != "based_on"
                    or not isinstance(proof, list) or "P144" not in proof):
                self.flag("unproven_adaptation")
        for row in self.scan("editions", graph["editions"].values()):
            self.reference(row.get("work_id"), graph["works"], "work")
        for i, pair in enumerate(graph["authorships"]):
            self.here = "authorships", i
            self.rows.add(self.here)
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                self.unique("authorship", *pair)
                self.reference(pair[0], graph["works"], "work")
                self.reference(pair[1], graph["authors"], "author")
            else:
                self.flag("invalid_authorship")

    def music(self, graph: dict) -> None:
        for section, fields, status in (
            ("soundtracks", ("movie", "album"), "verified_soundtrack"),
            ("composers", ("movie", "composer"), None),
            ("membership", ("release", "disc", "position"), "verified_recording_match"),
            ("usage", ("movie", "recording"), "verified_film_usage"),
        ):
            for row in self.scan(section, graph[section]):
                if section == "membership":
                    position = row.get("position")
                    self.unique(section, row.get("release"), row.get("disc"),
                                position if position is not None else row.get("sequence"))
                else:
                    self.unique(section, *(row.get(k) for k in fields))
                if section != "membership":
                    self.film(row, "movie")
                for field in ("album", "release", "recording"):
                    if field in fields or section == "membership":
                        self.reference(row.get(field), graph[field + "s"], field)
                if section == "membership" and _text(row.get("release")):
                    release = _object(graph["releases"].get(row["release"]))
                    if release.get("album") != row.get("album"):
                        self.flag("release_album_mismatch")
                if status and row.get("status") != status:
                    self.flag("unverified_" + section, "warning")
                if not row.get("evidence"):
                    self.flag("missing_music_evidence")
        for row in self.scan("spotify", graph["spotify"]):
            kind = row.get("kind")
            if kind not in ("album", "track", "artist"):
                self.flag("invalid_music_kind")
            else:
                index = {"album": "albums", "track": "recordings", "artist": "artists"}[kind]
                ref = row.get("reference")
                if not (kind == "album" and _text(ref) and ref in graph["releases"]):
                    self.reference(ref, graph[index], "music")
            if row.get("review"):
                self.flag("music_review", "warning")

    def platforms(self, graph: dict) -> None:
        observations = {}
        counts = Counter()
        for row in self.scan("observations", graph["observations"]):
            self.film(row)
            oid = row.get("observation_id")
            self.unique("observation", oid)
            if _text(oid):
                observations[oid] = (self.here, row)
            region = row.get("region")
            try:
                if not _text(region) or country(region) != region:
                    raise ValueError
            except ValueError:
                self.flag("invalid_region")
            self.reference(region, graph["regions"], "region")
            if row.get("current"):
                self.unique("current_region", row.get("tmdb_id"), region)
            if row.get("status") not in ("available", "no_offers_found"):
                self.flag("availability_review", "warning")
        for row in self.scan("offers", graph["offers"]):
            self.film(row)
            oid, pid, option = (row.get(k) for k in ("observation_id", "provider_id", "access_type"))
            self.unique("offer", oid, pid, option)
            self.reference(pid, graph["providers"], "provider")
            if not is_tmdb_id(pid) or not _text(option) or option not in OPTIONS or (
                    row.get("option") != OPTIONS[option][0]):
                self.flag("invalid_offer")
            if not _text(oid) or oid not in observations:
                self.flag("orphan_observation")
                continue
            counts[oid] += 1
            obs = observations[oid][1]
            if obs.get("status") == "no_offers_found" or any(
                    row.get(k) != obs.get(k) for k in ("tmdb_id", "region", "current", "status")):
                self.flag("offer_mismatch")
        for oid, (position, row) in observations.items():
            if row.get("status") == "available" and not counts[oid]:
                self.here = position
                self.flag("missing_offers")

    def outliers(self) -> None:
        """Use Tukey fences only for samples of eight or more usable values."""
        for field, values in self.metrics.items():
            series = pd.Series(values, dtype="float64")
            if len(series) < 8:
                continue
            low, high = np.percentile(series.to_numpy(), (25, 75))
            margin = 1.5 * (high - low)
            for i in series.index[~series.between(low - margin, high + margin)]:
                self.here = "movies", int(i)
                self.flag("outlier_" + field, "warning")

    def result(self, missing: list[str]) -> dict:
        """Expose disjoint row groups, plus an aggregate-only report."""
        bad, review = set(), set()
        for issue in self.findings:
            key = issue["section"], issue["index"]
            if key in self.rows:
                (review if issue["severity"] == "warning" else bad).add(key)
        review -= bad
        clean = self.rows - bad - review
        levels = Counter(x["severity"] for x in self.findings)
        state = ("blocked" if levels["critical"] or levels["error"] else
                 "partial" if missing else "review" if levels["warning"] else "ready")
        report = dict(utc=datetime.now(UTC).isoformat(), state=state, ready=state == "ready",
                      missing_sections=missing, checked=len(self.rows), clean=len(clean),
                      rejected=len(bad), review=len(review), severity=dict(levels),
                      codes=dict(Counter(x["code"] for x in self.findings)),
                      sections=dict(Counter(k for k, _ in self.rows)),
                      clean_pct=round(100 * len(clean) / len(self.rows), 2) if self.rows else None)
        return dict(report=report, findings=self.findings, rejected=sorted(bad),
                    review=sorted(review), clean=sorted(clean))


def validate(movies: Any, *, people: dict | None = None, books: dict | None = None,
             music: dict | None = None, platforms: dict | None = None) -> dict:
    """Validate merged movies and optional native graphs without mutating them."""
    audit = _Audit()
    audit.catalogue(records(movies))
    missing = []
    for name, graph, indexes, edges in (
        ("people", people, ("people",), ("relationships",)),
        ("books", books, ("works", "authors", "editions"), ("adaptations", "authorships")),
        ("music", music, ("albums", "recordings", "releases", "artists"),
         ("soundtracks", "composers", "membership", "usage", "spotify")),
        ("platforms", platforms, ("providers", "regions"), ("observations", "offers")),
    ):
        optional = name in ("books", "music")
        if graph is None:
            if not optional:
                missing.append(name)
            continue
        audit.here = name, 0
        if (not isinstance(graph, dict) or any(not isinstance(graph.get(k), dict) for k in indexes)
                or any(not isinstance(graph.get(k), list) for k in edges)):
            audit.flag("invalid_" + name + "_graph", "critical")
            continue
        if not optional and not any(graph[k] for k in edges):
            missing.append(name)
        # A verified film can have neither a source work nor an album. A failed
        # track match, identity conflict or unverified link still needs review.
        pending = graph.get("review")
        if optional and isinstance(pending, list):
            pending = [r for r in pending if not (
                isinstance(r, (tuple, list)) and r and r[0] == "unmatched"
                and ((name == "books" and len(r) == 3 and isinstance(r[2], str))
                     or (name == "music" and len(r) == 2 and r[1] in graph.get("no_album", [])))
                and type(r[1]) is int
            )]
        if pending or graph.get("invalid_references") or graph.get("conflicts"):
            audit.flag(name + "_pending", "warning")
        getattr(audit, name)(graph)
    audit.outliers()
    return audit.result(missing)
