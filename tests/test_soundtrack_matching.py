"""No live responses or Spotify metadata in fixtures."""

from copy import deepcopy

import pytest

from etl.transform.book_matching_runner import collect
from etl.transform.relationships import build_relationships
from etl.transform.soundtrack_matching import match_soundtracks, query, resolve, spotify_url
from etl.utils.exceptions import APIError

GID, RID, TID, AID = [f"00000000-1234-1234-1234-{i:012}" for i in range(4)]
SID = "Ab"*11
ISRC = "USAAA1234567"
ART = dict(name="Example",id=AID)
REC = {"id":TID,"title":"Song","isrcs":[ISRC],"artist-credit":[dict(artist=ART)],"length":1000}
TRACK = dict(type="track",id=SID,name="Song",artists=[dict(name="Example")],
             external_ids=dict(isrc=ISRC),duration_ms=1000)
MB = {"id":RID,"release-group":{"id":GID,"secondary-types":["Soundtrack"]},
      "title":"Film Score","media":[dict(position=1,tracks=[dict(position=1,recording=REC)])]}
WD = {"Q1":dict(claims=dict(P4947=["1"],P31=["Q11424"],P406=["Q2","Q3"])),
      "Q2":dict(claims=dict(P436=[GID],P2205=[SID]))}


def graph():
    crew = [dict(id=i,department="Sound",job="Original Music Composer" if i<3 else "Music Supervisor")
            for i in range(1,4)]
    return build_relationships([dict(id=i,title="Film",credits=dict(cast=[],crew=crew)) for i in (1,2)])


def test_graph():
    before = deepcopy(MB)
    g = match_soundtracks(graph(),WD,releases=[MB,MB],spotify=[TRACK,dict(type="album",id=SID)])
    assert len(query(g,"composers",movie=1)) == 2
    assert len(query(g,"soundtracks",movie=1)) == 2
    assert g["report"]["verified_albums"] == 2
    assert g["report"]["album_tracks"] == 1
    assert g["report"]["spotify_tracks"] == g["report"]["spotify_albums"] == 1
    assert g["report"]["musicbrainz_matches"] == 1
    assert query(g,"artists",recording=TID)[0]["id"] == AID
    assert not g["usage"] and MB == before
    assert g["releases"][RID]["group_id"] == GID


def test_many():
    usage = [dict(movie=i,recording=TID,verified=True,evidence=["ref"],method="cue_sheet") for i in (1,2)]
    g = match_soundtracks(graph(),WD,releases=[MB, MB | dict(id=AID)],usage=usage+usage)
    assert len(g["usage"]) == len(g["membership"]) == 2
    assert len(g["recordings"]) == 1


def test_title_only():
    g = match_soundtracks(graph(),{},releases=[MB],usage=[dict(movie=1,recording=TID)])
    assert not g["usage"] and not g["report"]["verified_albums"]
    assert g["report"]["missing_track_links"] == 1
    assert all(x["status"]=="candidate_match" for x in g["soundtracks"])


@pytest.mark.parametrize("suffix", [" Cover"," Live"," Remastered"," Karaoke"," Remix"])
def test_version(suffix):
    assert resolve(REC,[TRACK | dict(name="Song"+suffix)],"track")["status"]=="conflicting_match"


@pytest.mark.parametrize("change", [dict(artists=[]),dict(external_ids={}),dict(id=None),
                                    dict(type="playlist"),dict(artists=[dict(name="Else")]),
                                    dict(duration_ms=70000),dict(external_ids=dict(isrc="USAAA1234568"))])
def test_not_verified(change):
    assert not resolve(REC | dict(artists=[ART]),[TRACK | change],"track")["url"]


@pytest.mark.parametrize("kind", ["track","artist","album"])
def test_links(kind):
    row = dict(type=kind,id=SID)
    assert spotify_url(row,kind) == f"https://open.spotify.com/{kind}/{SID}"
    assert not spotify_url(row | dict(external_urls=dict(spotify="https://example.org/")),kind)
    assert not spotify_url(row | dict(type="playlist"),kind)


def test_ambiguous():
    result = resolve(dict(title="Song"), [TRACK,TRACK | dict(id="a"*22)],"track")
    assert result["status"]=="ambiguous_match" and not result["url"]


def test_conflicting_links():
    data = dict(spotify_id=SID,relations=[dict(url=dict(resource="https://open.spotify.com/track/"+"b"*22))])
    assert resolve(data,[TRACK],"track")["status"]=="conflicting_match"


@pytest.mark.parametrize("code", [401,403,404,429,500,503])
def test_restricted(code):
    stats = dict(attempts={},errors={})
    def factory(**kwargs):
        raise APIError(status_code=code)
    service = "musicbrainz" if code >= 500 else "spotify"
    collect(service,factory,2,None,stats)
    assert stats["errors"][service]["restricted"] == (code in (401,403,429))


def test_determinism():
    g = graph()
    assert match_soundtracks(g,WD,releases=[MB])["recordings"] == match_soundtracks(g,WD,releases=[MB])["recordings"]


def test_isrc():
    assert resolve(REC | dict(artists=[ART]), [TRACK],"track")["method"] == "isrc"


def test_credit_wd():
    g = graph()
    g["people"][1]["external_ids"] = dict(wikidata_id="Q5")
    wd = deepcopy(WD)
    wd["Q1"]["claims"]["P86"] = ["Q5"]
    check = match_soundtracks(g,wd)
    assert len(query(check,"composers",movie=1)) == 2
    assert len(query(check,"composers",movie=1,composer="Q5")[0]["evidence"]) == 2

def test_runner_routes_movies(monkeypatch):
    from etl.transform import soundtrack_matching_runner as runner
    def fake(name, cls, cap, action, stats):
        if name == "wikidata":
            action(object())
    def discover(client, films, hints, data, props):
        assert films[0]["tmdb_id"] == 1
        data.update(WD)
    monkeypatch.setattr(runner, "collect", fake)
    monkeypatch.setattr(runner, "discover", discover)
    monkeypatch.setattr(runner, "load_items", lambda *a: None)
    assert runner.run(graph=graph(), live=True,limit=1)["report"]["verified_albums"] == 2


def test_disc_placement():
    row = TRACK | dict(disc_number=2,track_number=1)
    result = match_soundtracks(graph(),WD,releases=[MB],spotify=[row])
    assert not result["report"]["spotify_tracks"]
    assert result["report"]["conflicts"] == 1


def test_failed_token(monkeypatch):
    from etl.transform import soundtrack_matching_runner as runner
    def fail(**kwargs):
        raise APIError(status_code=401)
    monkeypatch.setattr(runner,"SpotifyClient",fail)
    monkeypatch.setattr(runner,"WikidataClient",fail)
    monkeypatch.setattr(runner,"MusicBrainzClient",fail)
    data = build_relationships(dict(id=157336, credits={"cast":[],"crew":[]}))
    result = runner.run(graph=data,live=True)
    assert result["report"]["spotify_access"] == "api_access_restricted"
