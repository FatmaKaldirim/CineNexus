"""Raw JSON storage tests use synthetic envelopes in temporary directories."""

from concurrent.futures import ThreadPoolExecutor
from json import JSONDecodeError
from pathlib import Path

import pytest

from etl.config import Config
from etl.utils.exceptions import DataValidationError
from etl.utils.file_utils import RawJSONStore, safe_json_name


def record(**metadata: object) -> dict:
    return {
        "source": "tmdb", "entity_type": "movie", "source_id": 42,
        "language": "tr-TR", "region": "TR", "extraction_profile": "standard",
        "data": {
            "details": {"title": "Örnek Film", "budget": 0, "imdb_id": None}
        },
        **metadata,
    }


def test_writes_utf8_and_keeps_data(tmp_path: Path) -> None:
    store = RawJSONStore(tmp_path / "raw")
    assert not store.root.exists()
    path = store.record_path(record())
    assert not store.exists(path)
    written = store.write_record(record())
    assert written == store.root / "movies" / "42_tr-TR_TR_standard.json"
    assert "Örnek Film" in written.read_text(encoding="utf-8")
    assert store.read_json(path) == record()
    assert store.exists(path)
    assert not list(store.root.rglob("*.tmp"))


def test_default_store_uses_project_raw_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Config, "BASE_DIR", tmp_path)
    monkeypatch.setattr(Config, "RAW_DATA_DIR", tmp_path / "data" / "raw")
    store = RawJSONStore()
    assert store.root == tmp_path / "data" / "raw" / "tmdb"
    assert not store.root.exists()
    assert store.create_directory("runs") == store.root / "runs"


def test_read_rejects_missing_file_and_malformed_json(tmp_path: Path) -> None:
    store = RawJSONStore(tmp_path)
    with pytest.raises(FileNotFoundError):
        store.read_json("missing.json")
    (tmp_path / "broken.json").write_text('{"title":', encoding="utf-8")
    with pytest.raises(JSONDecodeError):
        store.read_json("broken.json")


def test_default_store_rejects_outside_project_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outside = tmp_path / "outside"
    monkeypatch.setattr(Config, "BASE_DIR", tmp_path / "project")
    monkeypatch.setattr(Config, "RAW_DATA_DIR", outside)
    with pytest.raises(DataValidationError):
        RawJSONStore()
    assert not outside.exists()


def test_json_round_trips_non_ascii_text(tmp_path: Path) -> None:
    store = RawJSONStore(tmp_path)
    data = {"names": ["Yıldızlararası", "東京", "🎬"]}
    store.write_json("unicode.json", data)
    assert store.read_json("unicode.json") == data


def test_names_separate_locales_profiles_and_custom_categories(
    tmp_path: Path,
) -> None:
    store = RawJSONStore(tmp_path)
    expected = store.record_path(record())
    assert store.record_path(record(region="US")) != expected
    assert store.record_path(record(language="en-US")) != expected
    assert store.record_path(record(extraction_profile="basic")) != expected
    custom = {
        "extraction_profile": "custom", "endpoint_categories": {
            "details": "/movie",
            "video": "/videos"
        }
    }
    path = store.record_path(record(**custom))
    assert path != expected
    assert path == store.record_path(record(
        extraction_profile="custom", endpoint_categories={
            "video": "/videos",
            "details": "/movie"
        }
    ))
    assert path != store.record_path(record(
        extraction_profile="custom", endpoint_categories={"details": "/movie"}
    ))


@pytest.mark.parametrize(
    "path",
    [
        "../outside.json", "/absolute.json", r"C:\outside.json",
        r"\\host\share\outside.json", r"C:outside.json", "tmp/../outside.json",
        "image.jpg", "file.json:stream", "CON.json",
    ],
)
def test_rejects_paths_that_are_unsafe_or_not_json(
    tmp_path: Path,
    path: str
) -> None:
    store = RawJSONStore(tmp_path / "raw")
    with pytest.raises(DataValidationError):
        store.write_json(path, {})
    assert not store.root.exists()


@pytest.mark.parametrize(
    "value",
    ["..", "../a", "aux", "unsafe.", "foo bar", "a/b", "a:b"]
)
def test_filename_validation(value: str) -> None:
    with pytest.raises(DataValidationError):
        safe_json_name(value)


def test_linked_child_path_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = RawJSONStore(tmp_path)
    linked = tmp_path / "linked"
    original = Path.is_symlink
    monkeypatch.setattr(
        Path,
        "is_symlink",
        lambda path: path == linked or original(path)
    )
    with pytest.raises(DataValidationError, match="Linked"):
        store.write_json("linked/data.json", {})


def test_atomic_failure_preserves_file_and_cleans_up(tmp_path: Path) -> None:
    store = RawJSONStore(tmp_path)
    target = "movies/example.json"
    store.write_json(target, {"title": "Örnek"})
    with pytest.raises(ValueError):
        store.write_json(target, {"value": float("nan")}, overwrite=True)
    assert store.read_json(target) == {"title": "Örnek"}
    assert not list(tmp_path.rglob("*.tmp"))
    with pytest.raises(FileExistsError):
        store.write_json(target, {"title": "other"})
    assert store.read_json(target) == {"title": "Örnek"}
    store.write_json(target, {"title": "updated"}, overwrite=True)
    assert store.read_json(target) == {"title": "updated"}
    assert not list(tmp_path.rglob("*.tmp"))


def test_concurrent_create_only_writers(tmp_path: Path) -> None:
    store = RawJSONStore(tmp_path / "raw")
    def write(value: int) -> int | None:
        try:
            store.write_json("race.json", {"value": value})
        except FileExistsError:
            return None
        return value

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(write, [1, 2]))
    winners = [outcome for outcome in outcomes if outcome is not None]
    assert len(winners) == 1
    assert store.read_json("race.json") == {"value": winners[0]}
