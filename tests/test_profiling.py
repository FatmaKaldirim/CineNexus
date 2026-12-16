"""Deterministic, synthetic read-only profile tests."""

import gzip
import json

import pandas as pd
import pytest

from etl.config import Config
from etl.transform import profile_runner as runner
from etl.transform.profiling import as_frame, chunks, preview, profile


@pytest.mark.parametrize("suffix,sep", [(".csv", ","), (".tsv", "\t"), (".tsv.gz", "\t")])
def test_bounded(tmp_path, suffix, sep):
    path = tmp_path / ("source" + suffix)
    data = (f"id{sep}value\n" + f"001{sep}2\n"*10000).encode()
    path.write_bytes(gzip.compress(data) if suffix.endswith("gz") else data)
    before = path.read_bytes()
    frames = list(chunks(path, 51, 20))
    assert [len(f) for f in frames] == [20, 20, 11]
    assert frames[0].iloc[0, 0] == "001"
    assert path.read_bytes() == before


def test_nested(tmp_path):
    data = {"credit": {"name": "test"}, "list": [{"x": 1}]}
    path = tmp_path / "nested.json"
    path.write_text(json.dumps([data, data]))
    frame = next(chunks(path))
    assert list(frame.columns) == ["list", "credit.name"]
    assert as_frame(data).shape == (1, 2)
    report = profile(frame, "test", "nested")
    assert report["duplicate_rows"] == 1
    assert report["fields"]["list"]["nested"] == 2


def test_stats():
    frame = pd.DataFrame({"duration_ms": ["0", "4", "bad", None],
                          "titleType": ["movie", "movie", "short", "short"]})
    before = frame.copy()
    report = profile(frame, "test", "rows")
    duration = report["fields"]["duration_ms"]
    assert duration["invalid"] == 1 and duration["zeros"] == 1
    assert duration["statistics"]["mean"] == 2
    assert duration["missing_pct"] == 25
    assert duration["dtype"] == str(frame.dtypes.iloc[0])
    assert report["memory_bytes"] == frame.memory_usage(deep=True).sum()
    assert report["fields"]["titleType"]["distribution"]["movie"] == 2
    pd.testing.assert_frame_equal(frame, before)
    json.dumps(report, allow_nan=False)


def test_secret():
    frame = as_frame({"api_key": "secretvalue", "token": 999999,
                      "message": "Bearer secretvalue", "url": "https://example.org/?key=X"})
    report = json.dumps(profile(frame, "test", "safe"))
    for value in ("secretvalue", "999999", "api_key", "https://"):
        assert value not in report


@pytest.mark.parametrize("data", [[], [{"x": None}], [{"x": ""}]])
def test_empty(data):
    frame = as_frame(data)
    assert len(preview(frame)["sample"]) == len(data)
    assert profile(frame, "test", "empty")["rows"] == len(data)


@pytest.mark.parametrize("filename", ["bad.xml", "bad.json", "bad.tsv.gz"])
def test_bad(tmp_path, filename):
    path = tmp_path / filename
    path.write_bytes(b"{")
    with pytest.raises((ValueError, OSError)):
        list(chunks(path))


@pytest.mark.parametrize("size", [0, True, -1, 10001])
def test_limit(size):
    with pytest.raises(ValueError):
        runner.inspect_source("imdb", size)


def test_offline(monkeypatch, tmp_path):
    monkeypatch.setattr(Config, "RAW_DATA_DIR", tmp_path)
    monkeypatch.setitem(runner.CLIENTS, "tmdb", (None, 1))
    assert not runner.inspect_source("tmdb")["profiles"]
    path = tmp_path / "tmdb"
    path.mkdir()
    (path / "test.json").write_text('[{"id":1}]')
    result = runner.inspect_source("tmdb", live=True)
    assert result["attempts"] == 0 and result["profiles"][0]["rows"] == 1

def test_absent_and_small_sample():
    report = profile(as_frame({"budget": 200, "id": 42}), "tmdb", "movie", "live_sample")
    assert "title" in report["absent_fields"]
    assert report["missing_pct"] == 0
    assert "statistics" not in report["fields"]["budget"]


def test_failed_source(monkeypatch, tmp_path):
    monkeypatch.setattr(Config, "RAW_DATA_DIR", tmp_path)
    def unavailable(**kwargs):
        raise OSError("hidden")
    monkeypatch.setitem(runner.CLIENTS, "musicbrainz", (unavailable, 2))
    report = runner.inspect_source("musicbrainz", live=True)
    assert report["status"] == "failed" and not report["profiles"]
    assert "hidden" not in json.dumps(report)
    assert "recording" in report["expected_only"]
