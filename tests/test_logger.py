"""ETL logging tests use isolated files and synthetic credentials."""

import logging
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from etl.config import Config
from etl.utils.logger import get_logger, setup_logging, shutdown_logging


@pytest.fixture(autouse=True)
def isolated_logging(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[Path]:
    shutdown_logging()
    monkeypatch.setattr(Config, "LOG_LEVEL", "INFO")
    monkeypatch.setattr(Config, "LOG_TO_CONSOLE", True)
    monkeypatch.setattr(Config, "LOG_TO_FILE", True)
    monkeypatch.setattr(Config, "LOG_MAX_BYTES", 5_242_880)
    monkeypatch.setattr(Config, "LOG_BACKUP_COUNT", 5)
    path = tmp_path / "logging" / "test.log"
    monkeypatch.setattr(Config, "LOG_FILE", path)
    yield path
    shutdown_logging()


def test_lookup_without_setup_has_no_file_side_effect(
    isolated_logging: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    get_logger("etl.unconfigured_test").warning("A pre-setup record")
    assert not isolated_logging.parent.exists()
    assert capsys.readouterr().err == ""


def test_console_file_format_level_and_utc(
    isolated_logging: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root_level = logging.getLogger().level
    root_handlers = logging.getLogger().handlers.copy()
    setup_logging()
    logger = get_logger("etl.logger_test")
    logger.debug("skip-debug")
    before = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    logger.info(
        "İstek başarılı",
        extra={"source": "Fixture", "operation": "http"},
    )
    after = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    console = capsys.readouterr().err
    file_text = isolated_logging.read_text(encoding="utf-8")
    assert file_text == console
    assert console.partition(" | ")[0] in {before, after}
    assert re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ \| INFO \| etl\.logger_test \| "
        r"source=Fixture \| operation=http \| İstek başarılı\n",
        console,
    )
    assert "skip-debug" not in console
    assert logging.getLogger().level == root_level
    assert logging.getLogger().handlers == root_handlers


def test_repeated_setup_does_not_duplicate_handlers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = setup_logging()
    handlers = root.handlers.copy()
    assert setup_logging().handlers == handlers
    assert get_logger("fixture") is get_logger("etl.fixture")
    get_logger("fixture").warning("one warning")
    assert capsys.readouterr().err.count("one warning") == 1


def test_reconfigure_and_release_windows_file(
    isolated_logging: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    setup_logging()
    log = get_logger("fixture")
    log.info("first entry")
    capsys.readouterr()
    handles = [
        handler for handler in logging.getLogger("etl").handlers
        if isinstance(handler, logging.FileHandler)
    ]
    assert handles and handles[0].stream is not None
    monkeypatch.setattr(Config, "LOG_TO_CONSOLE", False)
    monkeypatch.setattr(Config, "LOG_TO_FILE", False)
    setup_logging()
    log.warning("suppressed")
    assert handles[0].stream is None
    assert capsys.readouterr().err == ""
    assert "suppressed" not in isolated_logging.read_text(encoding="utf-8")
    isolated_logging.unlink()


@pytest.mark.parametrize("backup_count", [0, 2])
def test_rotation_keeps_the_configured_number_of_backups(
    isolated_logging: Path, backup_count: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Config, "LOG_MAX_BYTES", 260)
    monkeypatch.setattr(Config, "LOG_BACKUP_COUNT", backup_count)
    monkeypatch.setattr(Config, "LOG_TO_CONSOLE", False)
    setup_logging()
    log = get_logger("fixture")
    for number in range(12):
        log.info("entry-%02d %s", number, "x" * 80)
    shutdown_logging()

    files = sorted(isolated_logging.parent.glob("test.log*"))
    assert len(files) == backup_count + 1
    assert "entry-11" in isolated_logging.read_text(encoding="utf-8")
    assert all(path.stat().st_size <= 260 for path in files)
    assert all(
        "entry-00" not in path.read_text(encoding="utf-8") for path in files
    )


def test_logs_redact_structured_values_text_and_traceback(
    isolated_logging: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    setup_logging()
    log = get_logger("fixture")
    log.info("argument=%(client_secret)s", {"client_secret": "hidden-dict"})
    log.info("header %s", {"Cookie": "hidden-cookie"})
    log.warning("link https://example.test/?api_key=hidden-url")
    try:
        raise ValueError("unlabeled-private-detail")
    except ValueError:
        log.exception("upstream failure Authorization: Bearer hidden-token")
    file_text = isolated_logging.read_text(encoding="utf-8")
    console = capsys.readouterr().err
    for output in (file_text, console):
        assert output.count("[REDACTED]") >= 4
        assert "exception=ValueError" in output
        assert "Traceback" not in output
        assert all(
            secret not in output
            for secret in (
                "hidden-dict", "hidden-cookie", "hidden-url", "hidden-token",
                "unlabeled-private-detail",
            )
        )
