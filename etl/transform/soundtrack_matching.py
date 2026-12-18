"""Keep soundtrack evidence, catalogue identity and film usage independent."""

import re
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import islice
from datetime import UTC, datetime
from time import perf_counter
from urllib.parse import urlsplit

import pandas as pd

from etl.clients.musicbrainz_client import mbid
from etl.clients.spotify_client import spotify_id
from etl.extract.spotify_extractor import link
from etl.transform.book_matching import film_items, label, valid, values
from etl.transform.normalization import identity
from etl.utils.wikidata_identifiers import qid


def _name(value):
    return " ".join(value.casefold().replace("’", "'").split()) if isinstance(value, str) else ""


def _names(row):
    return {_name(x.get("name")) for x in row.get("artists", []) if isinstance(x, dict)} - {""}


def _versions(name):
    return set(re.findall(r"\b(?:live|remaster\w*|cover|karaoke|remix\w*|deluxe|expanded|concert|edit)\b",
                          _name(name)))


def spotify_url(row, kind):
    """Require a catalogue entity of the correct kind; reject mismatched supplied links."""
    if kind not in ("track", "album", "artist") or row.get("type") != kind:
        return None
    key = valid(spotify_id, row.get("id"))
    if not key or not isinstance(row.get("external_urls", {}), dict):
        return None
    url = row.get("external_urls", {}).get("spotify")
    if url is not None:
        return link(kind, row)
    if row.get("uri") is not None:
        return link(kind, row)
    return f"https://open.spotify.com/{kind}/{key}"


def _external(row, kind):
    """Extract only exact open.spotify.com entity paths from MB relations."""
    refs = set()
    if valid(spotify_id, row.get("spotify_id")):
        refs.add(row["spotify_id"])
    for rel in row.get("relations", []):
        url = (rel.get("url") or {}).get("resource") if isinstance(rel, dict) else None
        if isinstance(url, str) and re.fullmatch(
                "https://open.spotify.com/"+kind+"/[A-Za-z0-9]{22}", url):
            refs.add(urlsplit(url).path.split("/")[-1])
    return refs


def resolve(row: dict, candidates, kind: str) -> dict:
    """Only a unique direct ID or corroborated ISRC can verify a track."""
    refs = _external(row, kind)
    expected = _name(row.get("title") or row.get("name"))
    isrcs = {x for x in row.get("isrcs", []) if valid(identity, x, "isrc")}
    decisions = {}
    for obj in candidates:
        if obj.get("type") != kind or not valid(spotify_id, obj.get("id")):
            continue
        sid = obj["id"]
        direct = sid in refs
        code = (obj.get("external_ids") or {}).get("isrc")
        same_code = kind == "track" and code in isrcs
        name = _name(obj.get("name"))
        if not (direct or same_code or expected and name == expected):
            continue
        problems = []
        artists = _names(row) & _names(obj)
        if expected and name and expected != name:
            problems.append("title")
        if _names(row) and _names(obj) and not artists:
            problems.append("artist")
        if code and isrcs and not same_code:
            problems.append("isrc")
        if (refs and not direct) or len(refs) > 1:
            problems.append("identity")
        album = obj.get("album") or {}
        if row.get("album_title") and album.get("name"):
            if _versions(row["album_title"]) != _versions(album["name"]):
                problems.append("version")
        for k in ("disc_number", "track_number"):
            if row.get(k) and obj.get(k) and row[k] != obj[k]:
                problems.append(k)
        date = obj.get("release_date") or album.get("release_date")
        if date and row.get("date") and str(date)[:4] != str(row["date"])[:4]:
            problems.append("year")
        a, b = row.get("length"), obj.get("duration_ms")
        if type(a) is int and type(b) is int and abs(a-b) > 2000:
            problems.append("duration")
        url = spotify_url(obj,kind)
        if not url:
            problems.append("url")
        verified = direct or (same_code and artists and name and name == expected)
        status = ("conflicting_match" if problems else "verified_spotify_match"
                  if verified else "candidate_match")
        decisions[sid] = dict(status=status, id=sid, conflicts=problems,
                              method="external_id" if direct else "isrc" if same_code else "metadata",
                              url=url if status=="verified_spotify_match" else None)
    for method in ("external_id", "isrc", "metadata"):
        selected = [d for d in decisions.values() if d["method"] == method]
        if len(selected) == 1:
            return selected[0]
        if selected:
            return dict(status="ambiguous_match", candidates=selected, url=None)
    return dict(status="spotify_unavailable", url=None)


def _artists(row, artists):
    keys = []
    for credit in row.get("artist-credit", []):
        artist = credit.get("artist", {}) if isinstance(credit, dict) else {}
        key = valid(mbid, artist.get("id"))
        if key:
            artists.setdefault(key, dict(artist, artist_id=key, source="musicbrainz"))
            keys.append(key)
    return keys


def match_soundtracks(graph, entities, *, releases=(), recordings=(), spotify=(), usage=(),
                      track_limit=100, album_limit=10):
    """Build a graph from explicit evidence. A track list is not a cue sheet."""
    if not 1 <= track_limit <= 500 or not 1 <= album_limit <= 50:
        raise ValueError("Invalid catalogue bounds")
    start = perf_counter()
    stamp = datetime.now(UTC).isoformat()
    films = graph["films"]
    no_album = []
    albums, versions, tracks, artists = {}, {}, {}, {}
    composers, relations, membership, used, review = {}, {}, {}, {}, []
    for edge in graph["relationships"]:
        if edge.get("job") != "Original Music Composer":
            continue
        mid, pid = edge["tmdb_movie_id"], edge["tmdb_person_id"]
        if mid not in films or pid not in graph["people"]:
            review.append(("orphan",mid))
            continue
        person = graph["people"][pid]
        wd = valid(qid,(person.get("external_ids") or {}).get("wikidata_id"))
        ref = wd or edge["person_id"]
        composers[mid,ref] = dict(movie=mid, composer=ref, name=person.get("name"),
                                  credit=edge, evidence=["Original Music Composer"])
    groups = defaultdict(set)
    for mid, film in films.items():
        matches, status = film_items(film, entities)
        if len(matches) != 1:
            review.append((status,mid))
            continue
        fq = matches[0]
        for key in values(entities[fq], "P86"):
            if valid(qid,key):
                c = composers.setdefault((mid,key), dict(movie=mid, composer=key,
                    name=label(entities.get(key,{})), evidence=[]))
                c["evidence"].append("P86")
                c["film_qid"] = fq
        if not values(entities[fq], "P406"):
            no_album.append(mid)
            review.append(("unmatched", mid))
        for key in values(entities[fq], "P406"):
            if not valid(qid,key):
                continue
            data = entities.get(key,{})
            gids = [g for g in values(data,"P436") if valid(mbid,g)]
            refs = [s for s in values(data,"P2205") if valid(spotify_id,s)]
            if len(gids)>1 or len(refs)>1:
                review.append(("ambiguous_match",key))
            if len(gids)==1:
                groups[gids[0]].add(key)
            albums[key] = dict(album_id=key, qid=key, title=label(data), source=data,
                               group_id=gids[0] if len(gids)==1 else None,
                               spotify_id=refs[0] if len(refs)==1 else None)
            relations[mid,key] = dict(movie=mid, album=key, film_qid=fq, evidence=["P406"],
                                      status="verified_soundtrack")
    for album in albums.values():
        if album["group_id"] and len(groups[album["group_id"]]) > 1:
            review.append(("ambiguous_match",album["group_id"]))
    details = {r["id"]: r for r in recordings if valid(mbid,r.get("id"))}
    for release in islice(releases, album_limit):
        rid = valid(mbid,release.get("id"))
        group = release.get("release-group") or {}
        gid = valid(mbid,group.get("id"))
        if not rid or rid in versions:
            if not rid or versions[rid]["source"] != release:
                review.append(("conflicting_match",rid))
            continue
        targets = groups.get(gid,set())
        if len(targets)>1:
            review.append(("ambiguous_match",rid))
            continue
        key = next(iter(targets), "mb:"+(gid or rid))
        credited = _artists(release,artists)
        albums.setdefault(key,dict(album_id=key, group_id=gid, title=group.get("title") or release.get("title"),
                                   source=group))
        if not targets:
            for mid, film in films.items():
                title = _name(film.get("original_title") or film.get("title"))
                if title and title in _name(release.get("title")):
                    evidence = ["title"]
                    if "Soundtrack" in group.get("secondary-types", []):
                        evidence.append("soundtrack_class")
                    if film.get("release_year") and str(release.get("date", ""))[:4] == str(film["release_year"]):
                        evidence.append("year")
                    credits = {_name(c["name"]) for c in composers.values() if c["movie"] == mid}
                    if any(_name(artists[aid].get("name")) in credits - {""} for aid in credited):
                        evidence.append("composer_name")
                    relations[mid,key] = dict(movie=mid,album=key,evidence=evidence,
                                              status="candidate_match")
        versions[rid] = dict(release_id=rid, album=key, group_id=gid, source=release,
                             artist_ids=credited, artists=[artists[a] for a in credited],
                             title=release.get("title"), date=release.get("date"),
                             soundtrack="Soundtrack" in group.get("secondary-types",[]),
                             url="https://musicbrainz.org/release/"+rid,
                             status="verified_album_match" if targets else "candidate_match")
        sequence = 0
        for medium in release.get("media",[]):
            for row in medium.get("tracks",[]):
                if sequence >= track_limit:
                    break
                sequence += 1
                item = row.get("recording") or {}
                tid = valid(mbid,item.get("id"))
                if not tid:
                    review.append(("unmatched",rid,sequence))
                    continue
                rec = item | details.get(tid,{})
                ids = _artists(rec,artists) or _artists(row,artists)
                track = dict(rec, recording_id=tid, title=rec.get("title") or row.get("title"),
                             length=rec.get("length",row.get("length")), artist_ids=ids,
                             artists=[artists[a] for a in ids], source=rec,
                             url="https://musicbrainz.org/recording/"+tid)
                if tid in tracks and _name(tracks[tid]["title"]) != _name(track["title"]):
                    review.append(("conflicting_match",tid))
                tracks.setdefault(tid,track)
                disc, pos = medium.get("position"), row.get("position")
                slot = (rid,disc,pos if pos is not None else sequence)
                if slot in membership:
                    if membership[slot]["recording"] != tid:
                        review.append(("conflicting_match",slot))
                    continue
                membership[slot] = dict(album=key, release=rid, recording=tid, disc=disc,
                    position=pos, sequence=sequence, title=row.get("title"), length=row.get("length"),
                    artist_ids=ids, source=row, status="verified_recording_match", evidence=["mb_tracklist"])
    for claim in usage:
        mid, tid = claim.get("movie"), claim.get("recording")
        if (mid in films and tid in tracks and claim.get("verified") is True
                and claim.get("evidence") and claim.get("method") in ("cue_sheet","film_credits")):
            used[mid,tid] = dict(claim,status="verified_film_usage")
        else:
            review.append(("insufficient_evidence",mid))
    # Release placement belongs to an edge. Only use an unambiguous placement as evidence.
    placements = defaultdict(list)
    for edge in membership.values():
        placements[edge["recording"]].append(edge)
    for tid, items in placements.items():
        if len(items) == 1:
            step = items[0]
            tracks[tid].update(album_title=versions[step["release"]]["title"],
                               disc_number=step["disc"],track_number=step["position"])
    spotify = list(spotify)
    refs = {}
    for kind, index in (("album",albums),("album",versions),("track",tracks),("artist",artists)):
        for key, row in index.items():
            raw = row.get("source")
            outcome = resolve(raw | row if isinstance(raw, dict) else row, spotify, kind)
            refs[kind,key] = dict(outcome, kind=kind, reference=key)
            if outcome.get("url"):
                row.update(spotify_url=outcome["url"], spotify_id=outcome["id"])
            if outcome["status"] in ("ambiguous_match","conflicting_match","candidate_match"):
                review.append((outcome["status"],key))
    for section in (relations,membership,used,composers,refs):
        for edge in section.values():
            edge["checked_at"] = stamp
            edge["review"] = edge.get("status") in ("candidate_match","ambiguous_match","conflicting_match")
    for key, album in albums.items():
        album["composers"] = sorted({composer for mid, composer in composers if
                                     (mid,key) in relations and relations[mid,key]["status"] == "verified_soundtrack"})
    for tid, rec in tracks.items():
        rec["albums"] = sorted({edge["album"] for edge in placements[tid]})
        rec["composer_ids"] = [r["artist"]["id"] for r in rec.get("relations", [])
                               if isinstance(r,dict) and r.get("type") == "composer"
                               and isinstance(r.get("artist"), dict) and valid(mbid,r["artist"].get("id"))]
    verified = [r for r in relations.values() if r["status"]=="verified_soundtrack"]
    stats = Counter(x[0] for x in review)
    urls = {r["url"] for r in refs.values() if r.get("url")}
    report = dict(utc=stamp, films=len(films), composer_films=len({m for m,_ in composers}),
        composer_references=len({p for _,p in composers}), composer_edges=len(composers),
        soundtrack_films=len({r["movie"] for r in verified}), verified_albums=len({r["album"] for r in verified}),
        musicbrainz_matches=sum(v["status"]=="verified_album_match" for v in versions.values()),
        recordings=len(tracks), releases=len(versions), album_tracks=len(membership), film_uses=len(used),
        spotify_tracks=sum(bool(r["url"]) for r in refs.values() if r["kind"]=="track"),
        spotify_albums=sum(bool(r["url"]) for r in refs.values() if r["kind"]=="album"),
        links=len(urls), missing_track_links=sum(not refs["track",t]["url"] for t in tracks),
        candidates=sum(r["review"] for r in relations.values())+stats["candidate_match"],
        conflicts=stats["conflicting_match"], review=dict(stats),
        link_bytes=sum(int(pd.DataFrame(list(x.values())).memory_usage(deep=True).sum())
                       for x in (relations,composers,membership,used,refs)),
        seconds=round(perf_counter()-start,6))
    return deepcopy(dict(albums=albums,releases=versions,recordings=tracks,artists=artists,
        no_album=no_album, composers=list(composers.values()),soundtracks=list(relations.values()),usage=list(used.values()),
        membership=list(membership.values()),spotify=list(refs.values()),review=review,report=report))


def query(graph, section, **filters):
    """Filter edges by movie, composer, album, recording, status or reference."""
    if section in ("missing","links"):
        return [r for r in graph["spotify"] if bool(r.get("url")) == (section=="links")
                and all(r.get(k)==v for k,v in filters.items())]
    if section == "artists":
        return [graph["artists"][a] for a in graph["recordings"][filters["recording"]]["artist_ids"]]
    return [r for r in graph[section] if all(r.get(k)==v for k,v in filters.items())]
