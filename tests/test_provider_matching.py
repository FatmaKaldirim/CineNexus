"""Synthetic, deterministic regional and transport contracts."""

from copy import deepcopy
import json

import pandas as pd
import pytest
from requests import Response, Session

from etl.clients.tmdb_client import TMDbClient
from etl.config import Config
from etl.transform.provider_matching import OPTIONS, match_providers, query, watch_url
from etl.transform.provider_matching_runner import run
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy

A = dict(provider_id=1, provider_name="Sample", logo_path="/logo.jpg", display_priority=3)
B = dict(provider_id=2, provider_name="Sample", display_priority=1)
URL = "https://www.themoviedb.org/movie/10/watch?locale=TR"


def film(mid=10, day=1, **options):
    return dict(tmdb_id=mid, movie_id=f"film:tmdb:{mid}", imdb_id="tt0000010",
                fetched_at=f"2026-01-{day:02}T12:00:00+03:00",
                watch_providers=dict(id=mid, results=dict(TR=options)))


def test_options_and_preservation():
    raw = film(**{k: [A] for k in OPTIONS}, link=URL)
    raw["watch_providers"]["results"]["GB"] = {"buy": [A]}
    original = deepcopy(raw)
    graph = match_providers(raw)
    assert raw == original
    assert len(query(graph, movie=10)) == 5
    assert len(query(graph, region=None)) == 6
    assert len({x["relationship_id"] for x in graph["offers"]}) == 6
    for key, (option, _) in OPTIONS.items():
        edge, = query(graph, option=option)
        assert edge["access_type"] == key and edge["watch_url"] == URL
        assert edge["direct_url"] is None and edge["link_type"] == "tmdb_watch"
        assert edge["observed_at"].startswith("2026-01-01T09:")
    assert match_providers(raw)["offers"] == graph["offers"]


def test_multi_film_and_priority():
    rows = [film(rent=[A,B]), film(11, buy=[B])]
    g = match_providers(rows, providers=[A | dict(display_priorities={"TR":0})])
    assert [x["provider_id"] for x in query(g, movie=10)] == [1,2]
    assert len(query(g, provider_ids=[2], films_only=True)) == 2
    assert len(query(g, provider_ids=[1,2])) == 3
    assert g["report"]["providers"] == 2


def test_packages_and_conflicts():
    pkg = B | dict(provider_name="Sample Plus")
    g = match_providers(film(rent=[A,A,pkg], buy=[A | dict(provider_name="Example")]))
    assert len(g["providers"]) == 2 and g["report"]["duplicates"] == 1
    assert g["providers"][1]["review"]
    assert len(query(g, review=True)) == 2


def test_same_key_conflict():
    g = match_providers(film(rent=[A, A | dict(provider_name="Alt")]))
    assert not g["offers"] and g["report"]["conflicting_offers"] == 2
    assert g["observations"][0]["status"] == "conflicting_availability"


@pytest.mark.parametrize("pid", [None, 0, -1, True, 2.5, "1", {}])
def test_invalid_id(pid):
    g = match_providers(film(free=[dict(provider_id=pid)]))
    assert not g["offers"] and len(g["review"]) == 1
    assert g["observations"][0]["status"] == "invalid_provider_data"


@pytest.mark.parametrize("payload,status", [
    (None,"missing_provider_data"), ({},"invalid_provider_data"),
    ({"id":11,"results":{}},"invalid_provider_data"),
    ({"results":[]},"invalid_provider_data"), ({"results":{}},"region_not_listed"),
    ({"results":{"TR":None}},"invalid_provider_data"),
    ({"results":{"TR":{}}},"missing_provider_data"),
    ({"results":{"TR":{"rent":[]}}},"no_offers_found"),
    ({"results":{"TR":{"buy":False}}},"invalid_provider_data"),
    ({"results":{"TR":{"future":[A]}}},"unknown"),
])
def test_states(payload,status):
    g = match_providers(dict(id=10,watch_providers=payload))
    assert g["observations"][0]["status"] == status
    assert not g["offers"]


def test_region_support():
    g = match_providers(dict(id=10,results={"xx":{}, "gb":{"rent":[A]}}),supported=["GB"])
    assert g["report"]["invalid_regions"] == 1
    assert query(g,region="gb")[0]["region"] == "GB"
    assert query(g,observations=True,period="all")[0]["status"] == "unsupported_region"
    with pytest.raises(ValueError):
        query(g,region="USA")


def test_future_option():
    g = match_providers(film(future=[A], ads=[B]))
    assert g["review"][0][-1] == [A] and g["report"]["unknown_options"] == 1
    assert len(query(g, option="ad_supported")) == 1


def test_history():
    g = match_providers([film(day=2,buy=[A]),film(day=1,rent=[A]),
                         dict(id=10,error_status="api_error")], chunk_size=1)
    assert query(g)[0]["option"] == "purchase"
    assert query(g, period="history")[0]["option"] == "rental"
    assert g["report"]["statuses"]["api_error"] == 1
    empty = match_providers([film(rent=[A]),film(day=3,rent=[])])
    assert not query(empty) and len(query(empty,period="history")) == 1


def test_stale():
    g = match_providers(film(rent=[A]), as_of="2026-02-01T00:00:00Z", max_age_days=7)
    assert not query(g) and g["report"]["statuses"]["stale_observation"] == 1


@pytest.mark.parametrize("url", [URL.replace("https","http"), URL.replace("10","11"),
    URL.replace("TR","US"), URL+"&token=private", URL+"#frag",
    URL.replace(".org",".org.example.com"), "https://example.com/stream", 42])
def test_unsafe_urls(url):
    assert watch_url(url,10,"TR") is None
    g = match_providers(film(free=[A],link=url))
    assert g["report"]["invalid_urls"] == 1
    assert "private" not in json.dumps(g["report"])


def test_logo_and_repeated_input():
    raw = film(free=[A | dict(logo_path="../a.jpg"),B])
    df = pd.DataFrame([raw,raw],dtype=object)
    before = df.copy()
    g = match_providers(df,chunk_size=1)
    pd.testing.assert_frame_equal(before,df)
    assert g["report"]["duplicates"] == 2
    assert g["report"]["invalid_logos"] == g["report"]["missing_logos"] == 2


def test_stream():
    g = match_providers((film(i, rent=[A]) for i in range(1,1001)),chunk_size=25)
    assert len(g["offers"]) == 1000 and g["report"]["tr_films"] == 1000
    assert g["report"]["max_chunk_bytes"] < g["report"]["frame_bytes"]


def test_offline():
    data = film(rent=[A])
    row = dict(id=10,sources=dict(tmdb=data))
    assert run(rows=[row])["report"]["http_attempts"] == 0
    assert run(rows=[row])["selection"][0]["provider_id"] == 1


def transport(monkeypatch, sequence, budget, retries=0):
    """Send through the real client and retry policy using an in-memory adapter."""
    monkeypatch.setattr(Config,"TMDB_ACCESS_TOKEN","synthetic-test")
    monkeypatch.setattr(Config,"TMDB_BASE_URL","https://api.themoviedb.org/3")
    monkeypatch.setattr(Config,"TMDB_IMAGE_BASE_URL","https://image.tmdb.org/t/p/")
    calls = []
    def send(request, **kwargs):
        calls.append(request)
        status, body = sequence.pop(0)
        response = Response()
        response.status_code = status
        response.url = request.url
        response.request = request
        response._content = json.dumps(body).encode()
        response._content_consumed = True
        return response
    with Session() as session:
        session.trust_env = False
        monkeypatch.setattr(session.get_adapter("https://api.themoviedb.org"),"send",send)
        with TMDbClient(session=session,max_http_attempts=budget,rate_limiter=RateLimiter(),
                        retry_policy=RetryPolicy(max_retries=retries,base_delay=0,jitter=False)) as client:
            g = run(rows=[dict(id=10),dict(id=10),dict(id=11)],client=client,live=True,budget=budget)
    assert len(calls) == g["report"]["http_attempts"] <= budget
    return g


def responses():
    return [(200,dict(results=[dict(iso_3166_1="TR")])), (200,dict(results=[A])),
            (200,film(rent=[A])["watch_providers"])]


@pytest.mark.parametrize("status", [401,403,404,429,500,503])
def test_partial(monkeypatch,status):
    g = transport(monkeypatch,responses()+[(status,dict(message="hidden"))],4)
    assert len(query(g)) == 1 and query(g)[0]["logo_url"].endswith("logo.jpg")
    expected = "api_access_restricted" if status in (401,403,429) else "api_error"
    assert g["report"]["statuses"][expected] == 1
    assert "hidden" not in json.dumps(g["report"])


def test_budget(monkeypatch):
    g = transport(monkeypatch,responses(),3)
    assert g["report"]["errors"]["skipped"] == 1
    assert len(query(g)) == 1


def test_retry(monkeypatch):
    data = responses()
    data.insert(2,(503,{}))
    g = transport(monkeypatch,data,4,1)
    assert g["report"]["retries"] == 1 and len(query(g)) == 1
