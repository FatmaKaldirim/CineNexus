"""CLI action boundaries, simulated source calls and aggregate-only failures."""

import json
from contextlib import nullcontext
from unittest.mock import MagicMock

import pytest

from etl import pipeline
from etl.load import catalogue
from etl.utils.exceptions import DataValidationError, LoadError


@pytest.mark.parametrize("args", [
    [], ["--write"], ["--check", "--write"], ["--setup", "--live"],
    ["--live", "--limit", "4"], ["--live", "--movie", "1:Q1", "--movie", "2:Q1"],
    ["--live", "--movie", "1:Q1", "--movie", "1:Q2"], ["--live", "--movie", "1:bad"],
    ["--live", "--w"],
])
def test_bad_actions_are_inert(args, monkeypatch):
    blocked = MagicMock(side_effect=AssertionError)
    monkeypatch.setattr(pipeline, "acquire", blocked)
    monkeypatch.setattr(pipeline, "database", blocked)
    with pytest.raises(SystemExit) as result:
        pipeline.main(args)
    assert result.value.code == 2
    blocked.assert_not_called()


def test_live_dry_run_avoids_database(monkeypatch, capsys):
    monkeypatch.setattr(pipeline, "database", MagicMock(side_effect=AssertionError))
    acquire = MagicMock(return_value="private")
    monkeypatch.setattr(pipeline, "acquire", acquire)
    monkeypatch.setattr(pipeline, "load", lambda sample: {"written": False})
    assert pipeline.main(["--live", "--movie", "1:Q1"]) == 0
    assert acquire.call_args.kwargs["hints"] == {1: "Q1"}
    result = json.loads(capsys.readouterr().out)
    assert result["ok"] and not result["written"]


def test_setup_and_check_are_local(monkeypatch):
    monkeypatch.setattr(pipeline, "database", lambda: nullcontext("db"))
    monkeypatch.setattr(pipeline, "acquire", MagicMock(side_effect=AssertionError))
    install = MagicMock(return_value=18)
    monkeypatch.setattr(pipeline, "check_schemas", install)
    monkeypatch.setattr(pipeline, "check_indexes", lambda db, install: {})
    monkeypatch.setattr(pipeline, "audit", lambda db: {})
    assert pipeline.main(["--check"]) == 0
    install.assert_not_called()
    assert pipeline.main(["--setup"]) == 0
    install.assert_called_once_with("db", install=True)


def test_failed_preflight_is_safe(monkeypatch, capsys):
    monkeypatch.setattr(pipeline, "database", lambda: nullcontext("local"))
    monkeypatch.setattr(pipeline, "check_indexes", MagicMock(side_effect=LoadError("private")))
    monkeypatch.setattr(pipeline, "acquire", MagicMock(side_effect=AssertionError))
    assert pipeline.main(["--live", "--write"]) == 1
    output = capsys.readouterr().out
    assert "private" not in output and json.loads(output)["stage"] == "preflight"


def test_write_audits_after_load(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(pipeline, "database", lambda: nullcontext("local"))
    monkeypatch.setattr(pipeline, "check_indexes", lambda db: calls.append("check"))
    monkeypatch.setattr(pipeline, "acquire", lambda *a, **kw: calls.append("acquire"))
    monkeypatch.setattr(pipeline, "load", lambda sample, db, write: calls.append(write) or {})
    monkeypatch.setattr(pipeline, "audit", lambda db: calls.append("audit") or {})
    assert pipeline.main(["--live", "--write"]) == 0
    assert calls == ["check", "acquire", True, "audit"]
    assert json.loads(capsys.readouterr().out)["ok"]


def test_source_budget_on_failure(monkeypatch):
    tmdb = MagicMock()
    tmdb.__enter__.return_value = tmdb
    tmdb.http_attempts = 1
    tmdb.get_movie_details.return_value = {"id": 2}
    factory = MagicMock(return_value=tmdb)
    monkeypatch.setattr(catalogue, "TMDbClient", factory)
    attempts = {}
    with pytest.raises(DataValidationError):
        catalogue.acquire(1, attempts, hints={1: "Q1"})
    assert attempts == {"tmdb": 1}
    assert factory.call_args.kwargs["max_http_attempts"] == 2
    tmdb.get_movie_watch_providers.assert_not_called()


def test_bad_hint_fails_before_imdb(monkeypatch):
    tmdb, wd = MagicMock(), MagicMock()
    tmdb.__enter__.return_value = tmdb
    tmdb.get_movie_details.return_value = dict(id=1, imdb_id="tt0000001")
    tmdb.get_movie_watch_providers.return_value = dict(id=1, results={})
    wd.__enter__.return_value = wd
    monkeypatch.setattr(catalogue, "TMDbClient", lambda **kwargs: tmdb)
    monkeypatch.setattr(catalogue, "WikidataClient", lambda **kwargs: wd)
    monkeypatch.setattr(catalogue, "_entities", lambda *a: {"Q1": dict(claims={"P4947": ["2"]})})
    monkeypatch.setattr(catalogue, "IMDbExtractor", MagicMock(side_effect=AssertionError))
    with pytest.raises(DataValidationError):
        catalogue.acquire(1, {}, hints={1: "Q1"})
