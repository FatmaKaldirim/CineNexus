"""Run bounded, read-only profiles. No network unless --live is explicit."""

import argparse
from time import perf_counter
from uuid import uuid4

import pandas as pd

from etl.clients.google_books_client import GoogleBooksClient
from etl.clients.musicbrainz_client import MusicBrainzClient
from etl.clients.open_library_client import OpenLibraryClient
from etl.clients.spotify_client import SpotifyClient
from etl.clients.tmdb_client import TMDbClient
from etl.clients.wikidata_client import WikidataClient
from etl.config import Config
from etl.extract.spotify_extractor import metadata
from etl.transform.profiling import EXPECTED, STRUCTURE, IMDB, as_frame, bound, chunks, profile
from etl.utils.exceptions import CineNexusError
from etl.utils.file_utils import RawJSONStore
from etl.utils.logger import get_logger
from etl.utils.retry import RetryPolicy

CLIENTS = {"tmdb": (TMDbClient, 5), "open_library": (OpenLibraryClient, 2),
           "google_books": (GoogleBooksClient, 1), "wikidata": (WikidataClient, 1),
           "musicbrainz": (MusicBrainzClient, 2), "spotify": (SpotifyClient, 2)}
SOURCES = ("imdb", *CLIENTS)
ERRORS = (CineNexusError, ValueError, OSError, TypeError, KeyError, EOFError, RecursionError)


def _samples(source, client):
    """Only fixed public sample identifiers. No cross-source joins."""
    if source == "tmdb":
        movie = client.get_movie_details(438631, append_to_response=("credits", "keywords"))
        yield "movie", movie
        for key in ("cast", "crew"):
            yield key, movie["credits"][key]
        director = next((r for r in movie["credits"]["crew"] if r.get("job") == "Director"), None)
        if director:
            person = director["id"]
            yield "person", client.get_person_details(person)
            yield "filmography", client.get_person_movie_credits(person)
            yield "external_ids", client.get_person_external_ids(person)
        regions = client.get_movie_watch_providers(438631)["results"]
        yield "regions", [dict(country=k, link=v.get("link"),
                               **{t: len(v.get(t, [])) for t in ("flatrate", "rent", "buy")})
                          for k, v in regions.items()]
        yield "providers", [dict(country=k, movie_id=438631, option=t, **row)
                            for k, v in regions.items()
                            for t in ("flatrate", "rent", "buy", "ads", "free")
                            for row in v.get(t, [])]
    elif source == "open_library":
        yield "work", client.get_work("OL893414W")
        yield "edition", client.get_edition("OL27106944M")
    elif source == "google_books":
        yield "volume", client.get_volume("ydQiDQAAQBAJ")
    elif source == "wikidata":
        page = client.get_entities(["Q60834962", "Q190192"], ("P144", "P50", "P577", "P648"))
        yield "bindings", page["rows"]
    elif source == "musicbrainz":
        release = client.lookup("release", "469f0459-e626-4a23-8554-9ee61ca0fb9b")
        yield "release", release
        tracks = [t for medium in release.get("media", []) for t in medium.get("tracks", [])]
        yield "tracks", tracks
        if tracks and tracks[0].get("recording", {}).get("id"):
            yield "recording", client.lookup("recording", tracks[0]["recording"]["id"])
    elif source == "spotify":
        page = client.search("track", "album:Dune artist:Hans Zimmer", limit=5)
        yield "track_candidates", [metadata("track", row) for row in page["items"]]


def inspect_source(source: str, limit: int = 1000, live: bool = False) -> dict:
    """Prefer bounded local files and label each sample's provenance."""
    bound(limit)
    if source not in SOURCES or type(live) is not bool:
        raise ValueError("Invalid source or mode.")
    start = perf_counter()
    root = Config.RAW_DATA_DIR / source
    profiles, failures = [], []
    files = sorted(p for p in root.rglob("*") if p.is_file()
                   and p.resolve().is_relative_to(root.resolve())
                   and p.name.endswith((".json", ".csv", ".tsv", ".tsv.gz")))
    attempts = 0
    for i, path in enumerate(files[:10]):
        try:
            frames = list(chunks(path, limit))
            # Concatenate only chunks of the same bounded sample.
            frame = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
            category = path.name if path.name in IMDB else f"file_{i+1}"
            profiles.append(profile(frame, source, category, "local_prefix"))
        except ERRORS as exc:
            failures.append(type(exc).__name__)
    if not files and live and source in CLIENTS:
        cls, cap = CLIENTS[source]
        key = "max_attempts" if source in ("spotify", "musicbrainz") else "max_http_attempts"
        try:
            with cls(**{key: cap}, retry_policy=RetryPolicy(max_retries=0)) as client:
                try:
                    for category, rows in _samples(source, client):
                        frame = as_frame(rows[:limit] if isinstance(rows, list) else rows)
                        profiles.append(profile(frame, source, category, "live_sample"))
                finally:
                    if hasattr(client, "http_attempts"):
                        attempts = client.http_attempts
                    else:
                        attempts = client.stats["attempts"] + client.stats["http_attempts"]
        except ERRORS as exc:
            failures.append(type(exc).__name__)
    get_logger(__name__).info("profile source=%s attempts=%d failures=%s", source, attempts, failures)
    return dict(source=source, structure=STRUCTURE[source],
                status=("partial" if failures else "sampled") if profiles else
                ("failed" if failures else "unavailable"),
                expected_only={k: EXPECTED[k].split() for k in ("release", "recording")}
                if source == "musicbrainz" and not profiles else {},
                local_files=len(files), files_skipped=max(0, len(files)-10),
                profiles=profiles, errors=failures, attempts=attempts,
                seconds=round(perf_counter()-start, 3))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("all", *SOURCES), default="all")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    sources = SOURCES if args.source == "all" else (args.source,)
    reports = [inspect_source(s, args.limit, args.live) for s in sources]
    for report in reports:
        print(report["source"], report["status"], "files", report["local_files"], "HTTP", report["attempts"],
              "seconds", report["seconds"], "errors", report["errors"])
        for p in report["profiles"]:
            print(p["category"], p["scope"], p["rows"], "x", p["columns"],
                  "duplicates", p["duplicate_rows"], "bytes", p["memory_bytes"],
                  "missing_pct", p["missing_pct"], "absent", p["absent_fields"])
    if args.json:
        store = RawJSONStore(Config.PROCESSED_DATA_DIR / "profiles")
        print(store.write_json(f"profile_{uuid4().hex}.json", reports))


if __name__ == "__main__":
    main()
