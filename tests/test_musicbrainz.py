"""Offline MusicBrainz transport tests."""

from datetime import datetime, timedelta
from itertools import repeat
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import pytest

from etl.clients.musicbrainz_client import ENTITIES, MusicBrainzClient, mbid
from etl.config import Config
from etl.extract.musicbrainz_extractor import MusicBrainzExtractor
from etl.utils.exceptions import APIError, ConfigurationError, DataValidationError
from etl.utils.retry import RetryPolicy

ID = "01234567-1234-4321-8888-123456789012"


@pytest.fixture
def music(ol_http, monkeypatch):
    session, adapter = ol_http
    monkeypatch.setattr(Config, "MUSICBRAINZ_USER_AGENT", "Test/1 (https://example.org)")
    policy = RetryPolicy(max_retries=1, base_delay=0, jitter=False)
    with MusicBrainzClient(session=session, retry_policy=policy) as client:
        client.rate_limiter = Mock()
        yield client, adapter


@pytest.mark.parametrize("entity", ENTITIES)
def test_search(music, entity):
    client, adapter = music
    client.session.headers["Authorization"] = "secret"
    adapter.responses.append({"count": 1, "offset": 0, entity+"s": [{"id": ID}]})
    result = MusicBrainzExtractor(client).extract_candidates(entity, "Çöl")
    assert result["data"]["candidates"] == [{"id": ID}]
    request = adapter.calls[0][0]
    assert "secret" not in str(request.headers)
    assert "Çöl" in parse_qs(urlsplit(request.url).query)["query"][0]
    assert urlsplit(request.url).path == "/ws/2/" + entity


@pytest.mark.parametrize("bad", ["", None, True, "../", ID+"?key=x", "https://example.org"])
def test_id(bad):
    with pytest.raises(DataValidationError):
        mbid(bad)


def test_retry(music):
    client, adapter = music
    adapter.responses.extend([(503, {}, {}), {"id": ID, "title": "Test"}])
    with MusicBrainzExtractor(client) as extractor:
        record = extractor.extract_release(ID)
    assert client.rate_limiter.acquire.call_count == 2
    assert client.stats["retries"] == 1 and not client._closed
    assert "missing_media" in record["quality_issues"]


def test_partial(music):
    client, adapter = music
    adapter.responses.append({"count": 2, "offset": 0, "artists": [{"id": ID}, {}]})
    result = MusicBrainzExtractor(client).extract_candidates("artist", "test")
    assert result["status"] == "partial_success"


def test_budget(music):
    client, adapter = music
    client.limit = 1
    adapter.responses.append((503, {}, {}))
    for _ in range(2):
        with pytest.raises(APIError):
            client.lookup("artist", ID)
    assert len(adapter.calls) == 1


def test_unsafe(music):
    client, adapter = music
    with pytest.raises(ConfigurationError):
        client.get("https://other")
    with pytest.raises(DataValidationError):
        client.search("artist", " ", limit=True)
    assert not adapter.calls


SECOND_ID = "12345678-2345-4321-8888-123456789012"
THIRD_ID = "23456789-3456-4321-8888-123456789012"
TRACK_ID = "34567890-4567-4321-8888-123456789012"
RECORDING_ID = "45678901-5678-4321-8888-123456789012"


def test_batch_preserves_successes_and_counts_mixed_inputs(music):
    client, adapter = music
    first = {"id": ID, "name": "First", "aliases": [{"name": "Unchanged"}]}
    last = {"id": THIRD_ID, "name": "   "}
    adapter.responses.extend([first, (404, {}, {}), last])
    batch = MusicBrainzExtractor(client).extract_entities(
        "artist", iter([ID, "invalid", ID, SECOND_ID, None, THIRD_ID, SECOND_ID])
    )
    rows, summary = batch["records"], batch["summary"]

    assert [row["input_position"] for row in rows] == [1, 2, 4, 5, 6]
    assert [row["source_id"] for row in rows] == [ID, None, SECOND_ID, None, THIRD_ID]
    assert [row["status"] for row in rows] == [
        "success", "failed", "failed", "failed", "success"
    ]
    assert rows[0]["data"] == first
    assert rows[-1]["data"] == last
    assert rows[2]["errors"] == ["APIResourceNotFoundError"]
    assert all(row["data"] == {} for row in rows if row["status"] == "failed")
    assert summary["processed_records"] == 5
    assert summary["successful_records"] == 2
    assert summary["failed_records"] == 3
    assert summary["duplicates_skipped"] == summary["invalid_mbids"] == 2
    assert summary["http_attempts"] == len(adapter.calls) == 3
    assert summary["retry_count"] == 0
    assert summary["quality_issues"] == {
        "invalid_mbid": 1, "missing_mbid": 1, "missing_name": 1
    }
    assert summary["status"] == "partial_success"
    assert not summary["truncated"]
    assert summary["stop_reason"] is None
    assert [urlsplit(request.url).path for request, _ in adapter.calls] == [
        f"/ws/2/artist/{identifier}" for identifier in (ID, SECOND_ID, THIRD_ID)
    ]


def test_batch_record_limit_counts_invalid_rows_but_not_duplicates(music):
    client, adapter = music
    adapter.responses.append({"id": ID, "name": "Artist"})
    batch = MusicBrainzExtractor(client).extract_entities(
        "artist", [None, ID, ID, SECOND_ID], maximum=2
    )
    summary = batch["summary"]

    assert summary["processed_records"] == 2
    assert summary["http_attempts"] == len(adapter.calls) == 1
    assert summary["duplicates_skipped"] == summary["invalid_mbids"] == 1
    assert summary["truncated"] and summary["stop_reason"] == "record_limit"


def test_batch_bounds_an_unending_duplicate_stream(music):
    client, adapter = music
    adapter.responses.append({"id": ID, "name": "Artist"})
    summary = MusicBrainzExtractor(client).extract_entities(
        "artist", repeat(ID)
    )["summary"]

    assert summary["successful_records"] == len(adapter.calls) == 1
    assert summary["duplicates_skipped"] == 999
    assert summary["status"] == "partial_success"
    assert summary["stop_reason"] == "input_limit"


def test_batch_retry_obeys_budget_and_next_run_has_own_metrics(music, monkeypatch):
    client, adapter = music
    sleep = Mock()
    monkeypatch.setattr("etl.utils.retry.time.sleep", sleep)
    adapter.responses.extend([
        {"id": THIRD_ID, "name": "Previous work"},
        (503, {}, {"Retry-After": "1"}),
        {"id": ID, "name": "First batch"},
        {"id": SECOND_ID, "name": "Second batch"},
    ])
    client.lookup("artist", THIRD_ID)
    source = MusicBrainzExtractor(client)
    first = source.extract_entities("artist", [ID, SECOND_ID], max_http_attempts=2)
    assert client.rate_limiter.acquire.call_count == len(adapter.calls) == 3
    sleep.assert_called_once_with(1.0)
    second = source.extract_entities("artist", [SECOND_ID], max_http_attempts=1)

    first_summary, second_summary = first["summary"], second["summary"]
    assert first_summary["http_attempts"] == 2
    assert first_summary["retry_count"] == 1
    assert first_summary["status"] == "partial_success"
    assert first_summary["stop_reason"] == "budget"
    assert first["records"][0]["data"]["name"] == "First batch"
    assert second_summary["http_attempts"] == 1
    assert second_summary["retry_count"] == 0
    assert second_summary["status"] == "success"
    assert second_summary["stop_reason"] is None
    assert len(adapter.calls) == 4
    assert first_summary["run_id"] != second_summary["run_id"]
    for summary in (first_summary, second_summary):
        assert UUID(summary["run_id"]).version == 4
        start = datetime.fromisoformat(summary["started_at"])
        end = datetime.fromisoformat(summary["finished_at"])
        assert start.utcoffset() == end.utcoffset() == timedelta(0)
        assert end >= start and summary["duration_seconds"] >= 0


def test_batch_disables_retry_when_the_last_attempt_fails(music):
    client, adapter = music
    adapter.responses.append((500, {}, {}))
    summary = MusicBrainzExtractor(client).extract_entities(
        "artist", [ID, SECOND_ID], max_http_attempts=1
    )["summary"]

    assert summary["failed_records"] == 1
    assert summary["http_attempts"] == client.rate_limiter.acquire.call_count == 1
    assert summary["retry_count"] == 0
    assert summary["status"] == "failed"
    assert summary["stop_reason"] == "budget"


def test_batch_cannot_raise_the_remaining_client_budget(music):
    client, adapter = music
    client.limit = 2
    adapter.responses.extend([
        {"id": THIRD_ID, "name": "Earlier"},
        {"id": ID, "name": "First"},
    ])
    client.lookup("artist", THIRD_ID)
    summary = MusicBrainzExtractor(client).extract_entities(
        "artist", [ID, SECOND_ID], max_http_attempts=5
    )["summary"]

    assert summary["successful_records"] == summary["http_attempts"] == 1
    assert summary["stop_reason"] == "budget"
    assert len(adapter.calls) == 2


def test_batch_keeps_success_after_service_stop(music):
    client, adapter = music
    adapter.responses.extend([
        {"id": ID, "name": "Keep"},
        (503, {}, {}),
        (503, {}, {}),
    ])
    batch = MusicBrainzExtractor(client).extract_entities(
        "artist", [ID, SECOND_ID, THIRD_ID]
    )
    summary = batch["summary"]

    assert batch["records"][0]["data"]["name"] == "Keep"
    assert summary["successful_records"] == summary["failed_records"] == 1
    assert summary["status"] == "partial_success"
    assert summary["stop_reason"] == "stopped"
    assert summary["retry_count"] == 1
    assert summary["http_attempts"] == len(adapter.calls) == 3


def test_batch_restores_budget_when_input_iterator_raises(music):
    client, adapter = music
    adapter.responses.extend([
        {"id": ID, "name": "First"},
        {"id": SECOND_ID, "name": "Next operation"},
    ])

    def inputs():
        yield ID
        raise RuntimeError("Synthetic iterator failure")

    with pytest.raises(RuntimeError, match="Synthetic iterator failure"):
        MusicBrainzExtractor(client).extract_entities(
            "artist", inputs(), max_http_attempts=1
        )
    assert client.lookup("artist", SECOND_ID)["name"] == "Next operation"
    assert len(adapter.calls) == 2


def test_batch_respects_an_enclosing_request_budget(music):
    client, adapter = music
    adapter.responses.extend([
        {"id": ID, "name": "Within scope"},
        {"id": SECOND_ID, "name": "Outside scope"},
    ])
    with client.request_budget(1):
        summary = MusicBrainzExtractor(client).extract_entities(
            "artist", [ID, SECOND_ID], max_http_attempts=5
        )["summary"]
        assert summary["stop_reason"] == "budget"
        assert client.stop_reason == "budget"
    assert client.lookup("artist", SECOND_ID)["name"] == "Outside scope"


def test_batch_empty_input(music):
    client, adapter = music
    batch = MusicBrainzExtractor(client).extract_entities("artist", [])
    assert not batch["records"]
    assert batch["summary"]["status"] == "success"
    assert batch["summary"]["http_attempts"] == len(adapter.calls) == 0
    assert batch["summary"]["stop_reason"] is None


def test_batch_all_invalid_inputs_generate_no_requests(music):
    client, adapter = music
    batch = MusicBrainzExtractor(client).extract_entities("artist", [None, {}, "bad"])
    summary = batch["summary"]
    assert summary["status"] == "failed"
    assert summary["failed_records"] == summary["invalid_mbids"] == 3
    assert summary["quality_issues"] == {"missing_mbid": 1, "invalid_mbid": 2}
    assert summary["http_attempts"] == len(adapter.calls) == 0


@pytest.mark.parametrize("entity", ENTITIES)
def test_batch_uses_entity_specific_lookup(music, entity):
    client, adapter = music
    adapter.responses.append({"id": ID})
    batch = MusicBrainzExtractor(client).extract_entities(entity, [ID])
    assert batch["records"][0]["entity_type"] == entity
    assert batch["summary"]["entity_type"] == entity
    assert urlsplit(adapter.calls[0][0].url).path == f"/ws/2/{entity}/{ID}"


@pytest.mark.parametrize(
    ("entity", "inputs", "options"),
    [
        ("unknown", [ID], {}),
        ("release", ID, {}),
        ("release", b"invalid", {}),
        ("release", {"id": ID}, {}),
        ("release", None, {}),
        ("release", [ID], {"maximum": 0}),
        ("release", [ID], {"maximum": True}),
        ("release", [ID], {"maximum": 501}),
        ("release", [ID], {"max_http_attempts": 0}),
        ("release", [ID], {"max_http_attempts": True}),
        ("release", [ID], {"max_http_attempts": 501}),
    ],
)
def test_batch_validates_options_without_http(music, entity, inputs, options):
    client, adapter = music
    with pytest.raises(DataValidationError):
        MusicBrainzExtractor(client).extract_entities(entity, inputs, **options)
    assert not adapter.calls


def test_quality_keeps_complete_release_and_related_entities_intact(music):
    client, adapter = music
    payload = {
        "id": ID, "title": "Soundtrack", "date": "2024-02-29",
        "artist-credit": [{
            "name": "  Credited Artist  ", "joinphrase": "",
            "artist": {"id": THIRD_ID, "name": "Artist"},
        }],
        "release-group": {"id": SECOND_ID, "title": "Album"},
        "media": [{"format": "CD", "tracks": [{
            "id": TRACK_ID, "number": "A1", "title": "Track", "length": 1000,
            "recording": {"id": RECORDING_ID, "title": "Recording", "length": 1001},
        }]}],
    }
    adapter.responses.append(payload)
    result = MusicBrainzExtractor(client).extract_release(ID)

    assert result["data"] == payload
    assert result["quality_issues"] == []
    assert result["source_id"] == ID and result["entity_type"] == "release"


def test_quality_reports_nested_release_problems_without_changing_raw_data(music):
    client, adapter = music
    payload = {
        "id": ID, "title": None, "date": "2024-02-30",
        "artist-credit": [
            10, {"name": "", "artist": {"id": "malformed", "name": ""}, "joinphrase": 1},
            {"name": "Guest"},
        ],
        "release-group": {"id": None, "title": []},
        "media": [
            False,
            {"format": None, "tracks": []},
            {"format": "CD", "tracks": [
                None, None, {
                    "id": "", "title": "", "length": True,
                    "recording": {"id": "malformed", "title": None, "length": -1},
                },
                {"id": TRACK_ID, "number": "2", "title": "Other", "recording": []},
            ]},
            {"format": "Digital Media", "tracks": {}},
        ],
    }
    adapter.responses.append(payload)
    batch = MusicBrainzExtractor(client).extract_entities("release", [ID])
    record = batch["records"][0]

    assert record["data"] == payload
    assert record["status"] == "success"
    assert set(record["quality_issues"]) == {
        "missing_name", "invalid_release_date", "invalid_credit_entry",
        "missing_credit_name", "invalid_credit_joinphrase", "invalid_artist_mbid",
        "missing_artist_name", "missing_artist", "missing_release_group_mbid",
        "invalid_release_group_title", "invalid_media_entry", "missing_media_format",
        "missing_tracks", "invalid_tracks_entry", "missing_track_mbid",
        "missing_track_title", "missing_track_number", "invalid_track_length",
        "invalid_recording_mbid", "missing_recording_title",
        "invalid_recording_length", "missing_track_length", "invalid_recording",
        "invalid_tracks",
    }
    assert batch["summary"]["quality_issues"]["invalid_tracks_entry"] == 1


@pytest.mark.parametrize(
    ("value", "issue"),
    [
        (None, "missing_release_date"),
        ("", "missing_release_date"),
        ("2024", "release_date_year_precision"),
        ("2024-02", "release_date_month_precision"),
        ("2024-00", "invalid_release_date"),
        ("2023-02-29", "invalid_release_date"),
        (2024, "invalid_release_date"),
    ],
)
def test_quality_distinguishes_source_date_precision(music, value, issue):
    client, adapter = music
    adapter.responses.append({"id": ID, "date": value})
    result = MusicBrainzExtractor(client).extract_release(ID)
    assert result["data"]["date"] == value
    assert [flag for flag in result["quality_issues"] if "release_date" in flag] == [issue]


def test_quality_checks_release_group_without_requiring_media(music):
    client, adapter = music
    payload = {
        "id": ID, "title": "Album", "first-release-date": "2024",
        "artist-credit": "unexpected",
        "releases": [{"id": "malformed", "title": None}, False],
    }
    adapter.responses.append(payload)
    result = MusicBrainzExtractor(client).extract_entity("release-group", ID)

    assert result["data"] == payload
    assert set(result["quality_issues"]) == {
        "invalid_credit", "release_date_year_precision", "invalid_release_mbid",
        "missing_release_title", "invalid_releases_entry",
    }


def test_quality_checks_standalone_recording_duration(music):
    client, adapter = music
    payload = {
        "id": RECORDING_ID, "title": "Recording", "first-release-date": "2024-03",
        "artist-credit": [],
        "releases": {"id": SECOND_ID},
        "length": "1000",
    }
    adapter.responses.append(payload)
    result = MusicBrainzExtractor(client).extract_entity("recording", RECORDING_ID)

    assert result["data"] == payload
    assert set(result["quality_issues"]) == {
        "missing_credit", "release_date_month_precision", "invalid_recording_length",
        "invalid_releases",
    }


@pytest.mark.parametrize(
    ("payload", "issue", "error_code"),
    [
        ([], "unexpected_json_structure", "APIResponseError"),
        (None, "unexpected_json_structure", "APIResponseError"),
        ({"error": "Synthetic error"}, "unexpected_json_structure", "APIResponseError"),
        ({}, "missing_mbid", "APIResponseError"),
        ({"id": True}, "invalid_mbid", "APIResponseError"),
        ({"id": SECOND_ID}, "mbid_mismatch", "APIResponseError"),
        (b"{", "invalid_json", "APIInvalidJSONError"),
    ],
)
def test_quality_rejects_untrusted_top_level_payload(music, payload, issue, error_code):
    client, adapter = music
    adapter.responses.append(payload)
    result = MusicBrainzExtractor(client).extract_entity("artist", ID)

    assert result["status"] == "failed"
    assert result["source_id"] == ID
    assert result["data"] == {}
    assert result["errors"] == [error_code]
    assert result["quality_issues"] == [issue]


@pytest.mark.parametrize(
    ("row", "issue"), [([], "unexpected_json_structure"), ({"id": 7}, "invalid_mbid")]
)
def test_search_preserves_prior_candidates_when_a_row_is_malformed(music, row, issue):
    client, adapter = music
    adapter.responses.append({"count": 2, "offset": 0, "artists": [{"id": ID}, row]})
    result = MusicBrainzExtractor(client).extract_candidates("artist", "Test")

    assert result["status"] == "partial_success"
    assert result["data"]["candidates"] == [{"id": ID}]
    assert result["quality_issues"] == [issue]


def test_search_rejects_boolean_offset_as_an_invalid_json_structure(music):
    client, adapter = music
    adapter.responses.append({"count": 0, "offset": False, "artists": []})
    result = MusicBrainzExtractor(client).extract_candidates("artist", "Test")

    assert result["status"] == "failed"
    assert result["quality_issues"] == ["unexpected_json_structure"]
