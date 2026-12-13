"""Opt-in JSON storage beneath a caller-approved raw data directory."""

import json
import os
import re
from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path, PureWindowsPath
from tempfile import NamedTemporaryFile

from etl.config import Config
from etl.utils.exceptions import DataValidationError

_COMPONENT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,179}")
_WINDOWS_DEVICES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10)),
}
_RECORD_FOLDERS = {
    "movie": "movies", "person": "people", "collection": "collections",
    "company": "companies", "genres": "genres", "providers": "providers",
}


def _component(value: object) -> str:
    if type(value) is int and value > 0:
        value = str(value)
    if not isinstance(value, str) or (
        not _COMPONENT.fullmatch(value)
        or value.endswith(".")
        or value.split(".", 1)[0].upper() in _WINDOWS_DEVICES
    ):
        raise DataValidationError("Unsafe JSON file or directory name.")
    return value


def safe_json_name(*parts: str | int) -> str:
    """Build a portable filename from validated identifiers."""
    if not parts:
        raise DataValidationError(
            "A JSON filename needs at least one component."
        )
    return _component("_".join(_component(part) for part in parts) + ".json")


def _invalid_constant(_: str) -> None:
    raise DataValidationError("Non-finite numbers are not supported in JSON.")


def _canonical(path: Path) -> Path:
    resolved = path.resolve()
    if os.name == "nt":
        # Windows can alternate between ordinary and extended path spellings
        # while another writer is creating a file or directory.
        spelling = str(resolved)
        if spelling.startswith("\\\\?\\UNC\\"):
            return Path("\\\\" + spelling[8:])
        if re.match(r"^\\\\\?\\[A-Za-z]:\\", spelling):
            return Path(spelling[4:])
    return resolved


class RawJSONStore:
    """Operate under a trusted root. Construction never creates directories."""

    def __init__(self, root: Path | None = None) -> None:
        if root is None:
            root = Config.RAW_DATA_DIR / "tmdb"
            resolved = _canonical(root)
            if (
                root.is_symlink() or root.is_junction()
                or not resolved.is_relative_to(_canonical(Config.BASE_DIR))
                or resolved.parent != _canonical(Config.RAW_DATA_DIR)
            ):
                raise DataValidationError(
                    "Invalid project TMDb raw directory."
                )
        self.root = _canonical(Path(root))

    def resolve_path(self, relative: str | Path) -> Path:
        """Reject unsafe components, links, and paths outside the root."""
        path = Path(relative)
        if (
            not path.parts or path.is_absolute()
            or PureWindowsPath(path).anchor
        ):
            raise DataValidationError(
                "A relative JSON store path is required."
            )

        target = self.root
        for segment in path.parts:
            target /= _component(segment)
            if target.is_symlink() or target.is_junction():
                raise DataValidationError(
                    "Linked JSON store paths are not allowed."
                )
        if not _canonical(target).is_relative_to(self.root):
            raise DataValidationError("The JSON path leaves its storage root.")
        return target

    def create_directory(self, relative: str | Path) -> Path:
        """Create a requested directory within the configured root."""
        directory = self.resolve_path(relative)
        directory.mkdir(parents=True, exist_ok=True)
        return self.resolve_path(relative)

    def _json_path(self, relative: str | Path) -> Path:
        target = self.resolve_path(relative)
        if target.suffix.lower() != ".json":
            raise DataValidationError("The file must use the .json extension.")
        return target

    def exists(self, relative: str | Path) -> bool:
        """Check for a regular JSON file under the configured root."""
        return self._json_path(relative).is_file()

    def read_json(self, relative: str | Path) -> object:
        """Read UTF-8 JSON without changing source fields."""
        with self._json_path(relative).open(encoding="utf-8") as stream:
            return json.load(stream, parse_constant=_invalid_constant)

    def write_json(
        self, relative: str | Path, data: object, *, overwrite: bool = False
    ) -> Path:
        """Publish a complete JSON file. Replacing a file requires opt-in."""
        target = self._json_path(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target = self._json_path(relative)
        temporary: Path | None = None
        try:
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n", dir=target.parent,
                suffix=".tmp", prefix=".tmdb-", delete=False,
            ) as stream:
                temporary = Path(stream.name)
                json.dump(data, stream, ensure_ascii=False, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            if overwrite:
                os.replace(temporary, target)
            else:
                # Linking fails atomically if another writer won.
                os.link(temporary, target)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return target

    def record_path(self, record: Mapping[str, object]) -> Path:
        """Build a path from the entity, locale, and requested profile."""
        entity = _component(record.get("entity_type"))
        folder = _RECORD_FOLDERS.get(entity)
        if folder is None or record.get("source") != "tmdb":
            raise DataValidationError(
                "The raw record must be a supported TMDb entity."
            )
        source_id = record.get("source_id")
        if entity in {"genres", "providers"} and source_id is None:
            source_id = "catalog"
        elif type(source_id) is not int or source_id < 1:
            raise DataValidationError(
                "The record needs a positive TMDb source ID."
            )

        parts = [
            source_id,
            _component(record.get("language")),
            _component(record.get("region"))
        ]
        if profile := record.get("extraction_profile"):
            parts.append(_component(profile))
            if profile == "custom":
                endpoints = record.get("endpoint_categories")
                if not isinstance(endpoints, Mapping) or not endpoints:
                    raise DataValidationError(
                        "A custom record needs its endpoint categories."
                    )
                categories = sorted(
                    _component(category) for category in endpoints
                )
                signature = sha256(
                    ",".join(categories).encode("ascii")
                ).hexdigest()
                parts.append(signature[:16])
        return Path(folder) / safe_json_name(*parts)

    def write_record(
        self,
        record: Mapping[str, object],
        *,
        overwrite: bool = False
    ) -> Path:
        """Explicitly persist an authorized raw envelope at its record path."""
        return self.write_json(
            self.record_path(record),
            record,
            overwrite=overwrite
        )
