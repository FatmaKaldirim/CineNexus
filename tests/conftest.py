"""Synthetic Requests transport for Open Library tests."""

import json
from collections import deque

import pytest
from requests import Response, Session
from requests.adapters import HTTPAdapter

from etl.clients.open_library_client import OpenLibraryClient
from etl.utils.rate_limiter import RateLimiter
from etl.utils.retry import RetryPolicy


class ScriptedAdapter(HTTPAdapter):
    def __init__(self) -> None:
        super().__init__(max_retries=0)
        self.responses = deque()
        self.calls = []

    def send(self, request, **kwargs):
        self.calls.append((request, kwargs))
        assert self.responses, "Unexpected transport call"
        result = self.responses.popleft()
        if isinstance(result, Exception):
            raise result
        status, payload, headers = result if isinstance(result, tuple) else (200, result, {})
        response = Response()
        response.status_code = status
        response.headers.update(headers)
        response.url = request.url
        response.request = request
        response.encoding = "utf-8"
        response._content = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        return response


@pytest.fixture
def ol_http():
    with Session() as session:
        session.trust_env = False
        adapter = ScriptedAdapter()
        session.mount("https://", adapter)
        yield session, adapter


@pytest.fixture
def ol_client(ol_http):
    session, adapter = ol_http
    with OpenLibraryClient(
        session=session, rate_limiter=RateLimiter(),
        retry_policy=RetryPolicy(max_retries=2, base_delay=0, jitter=False),
    ) as client:
        yield client, adapter

@pytest.fixture
def books(monkeypatch, ol_http):
    """Reuse the in-memory transport, with synthetic credentials only."""
    from etl.clients.google_books_client import GoogleBooksClient
    from etl.config import Config

    monkeypatch.setattr(Config, "GOOGLE_BOOKS_API_KEY", "synthetic-secret")
    session, adapter = ol_http
    with GoogleBooksClient(
        session=session, rate_limiter=RateLimiter(),
        retry_policy=RetryPolicy(max_retries=1, base_delay=0, jitter=False),
    ) as client:
        yield client, adapter

@pytest.fixture
def wd(monkeypatch, ol_http):
    from etl.clients.wikidata_client import WikidataClient
    from etl.config import Config

    monkeypatch.setattr(Config, "WIKIDATA_USER_AGENT", "Fixture/1 (https://example.org/test)")
    session, adapter = ol_http
    with WikidataClient(
        session=session, rate_limiter=RateLimiter(),
        retry_policy=RetryPolicy(max_retries=1, base_delay=0, jitter=False),
    ) as client:
        yield client, adapter
