"""Run bounded film and edition checks; persist aggregate counters only."""

from datetime import UTC, datetime
from time import perf_counter

from etl.clients.google_books_client import GoogleBooksClient
from etl.clients.open_library_client import OpenLibraryClient
from etl.clients.wikidata_client import WikidataClient
from etl.config import Config
from etl.transform.book_matching import match_books, valid, values
from etl.transform.matching_runner import fetch, local_movies, options, publish, run as catalogue
from etl.transform.merging import merge_movies
from etl.utils.exceptions import CineNexusError
from etl.utils.logger import get_logger
from etl.utils.retry import RetryPolicy
from etl.utils.wikidata_identifiers import from_uri, qid

# Discovery hints only. A response has to independently confirm source IDs.
SAMPLE = {438631:'Q60834962',238:'Q47703',70160:'Q212965',4348:'Q270385',278:'Q172241',120:'Q127367',121:'Q164963',122:'Q131074'}


def collect(name, cls, cap, action, stats):
    """Keep earlier results if one provider stops. Never report raw error bodies."""
    options = {"max_attempts" if name in ("spotify", "musicbrainz") else "max_http_attempts": cap}
    client = None
    try:
        with cls(**options, retry_policy=RetryPolicy(max_retries=0)) as client:
            action(client)
    except (CineNexusError, OSError, ValueError, KeyError, TypeError) as exc:
        code = getattr(exc, "status_code", None)
        stats["errors"][name] = dict(error=type(exc).__name__, code=code,
                                     restricted=code in (401, 403, 429))
        get_logger(__name__).warning("Source unavailable source=%s status=%s", name, code)
    finally:
        counts = getattr(client, "stats", {})
        stats.setdefault("failed_attempts", {})[name] = counts.get("errors",0)
        stats["attempts"][name] = getattr(client, "http_attempts",
            counts.get("attempts", 0)+counts.get("http_attempts", 0))


def load_items(client, keys, entities, props=()):
    """Fetch claims or labels, refusing incomplete claim pages."""
    keys = list(dict.fromkeys(keys))
    size = Config.WIKIDATA_BATCH_SIZE
    for i in range(0, len(keys), size):
        batch = keys[i:i+size]
        page = client.get_entities(batch, props) if props else client.get_labels(batch, "en")
        if page["truncated"]:
            if len(batch) == 1:
                raise ValueError("Incomplete claims")
            half = len(batch)//2
            load_items(client, batch[:half], entities, props)
            load_items(client, batch[half:], entities, props)
            continue
        for row in page["rows"]:
            key = from_uri(row["item"]["value"])
            if key not in batch:
                raise ValueError("Unexpected entity")
            item = entities.setdefault(key, dict(claims={}, fetched_at=datetime.now(UTC).isoformat()))
            if props:
                item["claims"].setdefault(row["prop"]["value"], []).append(row["value"])
            else:
                item["label"] = row["label"]["value"]


def discover(client, films, hints, entities, props):
    keys = []
    for movie in films:
        mid = movie["tmdb_id"]
        if mid in hints:
            keys.append(hints[mid])
        else:
            page = client.find_by_tmdb_movie_id(mid)
            if not page["truncated"]:
                keys.extend(from_uri(row["item"]["value"]) for row in page["rows"])
    if keys:
        load_items(client, keys, entities, props)


def run(*, ids=(), limit=8, live=False, movies=None, entities=None, **inputs):
    """Select local movies or explicitly opt into the limited live sample."""
    start = perf_counter()
    if type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError("Invalid sample limit")
    stats = dict(attempts={}, errors={})
    entities = dict(entities or {})
    if movies is None:
        if live:
            rows, _, meta = fetch(list(ids or SAMPLE)[:limit], ())
            stats["attempts"]["tmdb"] = meta["attempts"]
            if meta["errors"]:
                stats["errors"]["tmdb"] = meta["errors"]
        else:
            rows = [x for x in local_movies(10000) if not ids or x.get("id") in ids][:limit]
        try:
            movies = catalogue(rows)["movies"]
        except (CineNexusError, OSError) as exc:
            stats["errors"]["imdb"] = type(exc).__name__
            movies = merge_movies(rows, [])["movies"]
    movies = ([movies] if isinstance(movies, dict) else list(movies))[:limit]
    if live and movies:
        def wd(client):
            discover(client, movies, SAMPLE, entities, ("P345","P4947","P144","P31"))
            works = sorted({w for item in entities.values() for w in values(item,"P144") if valid(qid,w)})
            load_items(client, works, entities, ("P31","P50","P577","P648","P675"))
            load_items(client, works, entities)
            load_items(client, [a for w in works for a in values(entities.get(w,{}),"P50")], entities)
        collect("wikidata", WikidataClient, 14, wd, stats)
        ol, editions, volumes = [], [], []

        def library(client):
            if any(m["tmdb_id"] == 438631 for m in movies):
                editions.append(client.get_edition("OL27106944M"))
                ol.append(client.get_work("OL893414W"))
            for item in list(entities.values()):
                keys = values(item, "P648")
                if len(keys) == 1 and keys[0].endswith("W") and len(ol) < 5:
                    ol.append(client.get_work(keys[0]))
        collect("open_library", OpenLibraryClient, 6, library, stats)
        if any(m["tmdb_id"] == 438631 for m in movies):
            def google(client):
                volumes.append(client.get_volume("ydQiDQAAQBAJ"))
                for v in client.search_by_isbn("9780143111580", max_results=3)["items"]:
                    if v.get("id") != volumes[0]["id"]:
                        volumes.append(v)
            collect("google_books", GoogleBooksClient, 2, google, stats)
        inputs.update(ol_works=ol, editions=editions, volumes=volumes)
    result = match_books(movies, entities, **inputs)
    result["report"].update(**stats, elapsed=round(perf_counter()-start, 5))
    return result


if __name__ == "__main__":
    args = options()
    graph = run(ids=args.movie_id or (), live=args.live, limit=args.limit)
    publish(graph["report"], args, "book_matching")
