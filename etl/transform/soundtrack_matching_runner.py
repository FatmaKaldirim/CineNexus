"""Bounded soundtrack checks. Spotify metadata stays in process."""

import argparse
from time import perf_counter

from etl.clients.musicbrainz_client import MusicBrainzClient, mbid
from etl.clients.spotify_client import SpotifyClient
from etl.clients.wikidata_client import WikidataClient
from etl.config import Config
from etl.extract.musicbrainz_extractor import MusicBrainzExtractor
from etl.extract.spotify_extractor import SpotifyExtractor, metadata
from etl.transform.book_matching import valid, values
from etl.transform.book_matching_runner import collect, discover, load_items
from etl.transform.matching_runner import publish
from etl.transform.relationships_runner import run as credits
from etl.transform.soundtrack_matching import _name, _versions, match_soundtracks

SAMPLE = {157336:"Q13417189",27205:"Q25188",438631:"Q60834962",98:"Q128518",120:"Q127367"}
# Search inputs are user-supplied hypotheses, not evidence of a soundtrack.
CASES = {
    157336: ("Interstellar", "Hans Zimmer", ["Cornfield Chase", "Day One"]),
    27205: ("Inception", "Hans Zimmer", ["Time", "Dream Is Collapsing"]),
    438631: ("Dune", "Hans Zimmer", ["Paul's Dream"]),
    98: ("Gladiator", "Lisa Gerrard", ["Now We Are Free"]),
    120: ("The Fellowship of the Ring", "Howard Shore", ["Concerning Hobbits"]),
}


def _spotify(client, cases, candidates, checks):
    """Compare catalog search and detail in memory. A verified URL is not a movie credit."""
    source = SpotifyExtractor(client)
    for mid, title, artist, track in cases:
        rows = source.extract_candidates("track", track=track, artist=artist, album=title if mid == 157336 else None)["data"]["candidates"]
        hits = [x for x in rows if _name(x["name"]) == _name(track)
                and _name(title) in _name(x["album_name"])
                and not _versions(x["album_name"])
                and any(_name(a["name"]) == _name(artist) for a in x["artists"])]
        check = dict(movie=mid, input=track, status="unmatched")
        checks.append(check)
        if len(hits) != 1:
            check["status"] = "ambiguous_match" if hits else "unmatched"
            continue
        hit = hits[0]
        raw = client.get_detail("track", hit["id"])
        detail = metadata("track", raw)
        if (not detail["spotify_url"] or not detail["album_url"]
                or any(hit[k] != detail[k] for k in ("name","album_id","spotify_url","album_url"))
                or not any(_name(a["name"]) == _name(artist) for a in detail["artists"])):
            check["status"] = "conflicting_match"
            continue
        candidates.extend([raw, raw["album"], *raw.get("artists",[])])
        check.update(status="candidate_match", method="search_and_detail",
                     track_url=detail["spotify_url"], album_url=detail["album_url"],
                     track_id=detail["id"], album_id=detail["album_id"])


def _music(client, films, entities, albums, rows, details, errors):
    """Prefer a release belonging to a Wikidata-linked group over a title hit."""
    source = MusicBrainzExtractor(client)
    for mid, film in films.items():
        if len(rows) >= albums or client.stop_reason:
            break
        title, artist, wanted = CASES.get(mid,(film.get("title"),None,[]))
        if not title:
            continue
        selected = []
        for aid in values(entities.get(SAMPLE.get(mid),{}),"P406"):
            for group in values(entities.get(aid,{}),"P436"):
                if valid(mbid,group):
                    data = client.lookup("release-group",group)
                    selected.extend(r for r in data.get("releases",[]) if valid(mbid,r.get("id")))
        if not selected:
            result = source.extract_candidates("release",title,artist=artist,maximum=3)
            if result["errors"]:
                errors["musicbrainz"] = result["errors"]
                break
            selected = result["data"]["candidates"]
        if not selected:
            continue
        selected.sort(key=lambda r: (bool(_versions(r.get("title"))),r.get("date") or "9999"))
        release = client.lookup("release",selected[0]["id"])
        rows.append(release)
        for medium in release.get("media",[]):
            for entry in medium.get("tracks",[]):
                rec = entry.get("recording") or {}
                if (valid(mbid,rec.get("id")) and _name(entry.get("title")) in {_name(t) for t in wanted}
                        and not client.stop_reason and client.stats["attempts"] < 14):
                    details.append(client.lookup("recording",rec["id"]))


def run(*, ids=(), limit=5, album_limit=5, track_limit=100, live=False,
        graph=None, entities=None, releases=(), recordings=(), spotify=()):
    """Keep a partial graph if any independent provider is unavailable."""
    if not 1 <= limit <= 10 or not 1 <= album_limit <= 50 or not 1 <= track_limit <= 500:
        raise ValueError("Invalid sample limits")
    start = perf_counter()
    stats = dict(attempts={}, errors={})
    if graph is None:
        graph = credits(ids=list(ids or SAMPLE) if live else ids, limit=limit, live=live)
    else:
        keys = [k for k in graph["films"] if not ids or k in ids][:limit]
        graph = dict(graph, films={k: graph["films"][k] for k in keys},
                     relationships=[e for e in graph["relationships"] if e["tmdb_movie_id"] in keys])
    stats["attempts"]["tmdb"] = graph.get("report",{}).get("attempts",0)
    if graph.get("report",{}).get("errors"):
        stats["errors"]["tmdb_or_imdb"] = graph["report"]["errors"]
    data, rows, details, candidates, checks = dict(entities or {}), list(releases), list(recordings), list(spotify), []
    films = graph["films"]
    if live and films:
        def wd(client):
            discover(client,list(films.values()),SAMPLE,data,("P345","P4947","P31","P406","P86"))
            keys = [k for item in data.values() for k in values(item,"P406")]
            load_items(client,keys,data,("P436","P2205","P31"))
            load_items(client,keys+[k for item in data.values() for k in values(item,"P86")],data)
        collect("wikidata",WikidataClient,13,wd,stats)
        collect("musicbrainz",MusicBrainzClient,15,
                lambda c: _music(c,films,data,album_limit,rows,details,stats["errors"]),stats)
        cases = [(mid,title,artist,track) for mid,(title,artist,songs) in CASES.items()
                 if mid in films for track in songs][:track_limit]
        if cases:
            collect("spotify",SpotifyClient,min(15,Config.SPOTIFY_LIVE_TEST_MAX_REQUESTS),
                    lambda c: _spotify(c,cases,candidates,checks),stats)
    out = match_soundtracks(graph,data,releases=rows,recordings=details,spotify=candidates,
                            track_limit=track_limit,album_limit=album_limit)
    out["catalogue_checks"] = checks
    valid_checks = [x for x in checks if x.get("track_url")]
    error = stats["errors"].get("spotify", {})
    access = ("api_access_restricted" if error.get("restricted") else "spotify_unavailable"
              if error else "checked" if checks else "not_requested")
    out["report"].update(**stats, spotify_access=access,
        catalogue_links=len({x[k] for x in valid_checks for k in ("track_url","album_url")}),
        catalogue_pairs=len(valid_checks),
        catalogue_albums=len({x["album_id"] for x in valid_checks}),
        catalogue_unresolved=len(checks)-len(valid_checks),
        restricted_sources=sum(isinstance(x,dict) and bool(x.get("restricted")) for x in stats["errors"].values()),
        elapsed=round(perf_counter()-start,5))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--movie-id",action="append",type=int)
    parser.add_argument("--limit",type=int,default=5)
    parser.add_argument("--albums",type=int,default=5)
    parser.add_argument("--tracks",type=int,default=100)
    for flag in ("live","dry-run","json","show-links"):
        parser.add_argument("--"+flag,action="store_true")
    args = parser.parse_args()
    result = run(ids=args.movie_id,limit=args.limit,album_limit=args.albums,
                 track_limit=args.tracks,live=args.live)
    publish(result["report"],args,"soundtrack_matching")
    if args.show_links:
        for row in result["catalogue_checks"]:
            if row.get("track_url"):
                print("Spotify · film adayı",row["movie"],row["input"],row["track_id"],
                      row["track_url"],row["album_id"],row["album_url"])


if __name__ == "__main__":
    main()
