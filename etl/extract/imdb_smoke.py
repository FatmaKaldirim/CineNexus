"""Opt-in local validation of the authorized IMDb archives."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass

from etl.config import Config
from etl.extract.imdb_extractor import IMDbExtractor
from etl.utils.exceptions import (
    ConfigurationError,
    DataValidationError,
    ExtractionError,
)

_FILMS = {
    "tt0816692": ("Interstellar", 2014),
    "tt1160419": ("Dune", 2021),
    "tt0111161": ("The Shawshank Redemption", 1994),
    "tt0068646": ("The Godfather", 1972),
}


def _peak_working_set() -> int | None:
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD), ("page_faults", wintypes.DWORD),
            ("peak_working_set", ctypes.c_size_t),
            ("working_set", ctypes.c_size_t),
            ("peak_paged_pool", ctypes.c_size_t),
            ("paged_pool", ctypes.c_size_t),
            ("peak_nonpaged_pool", ctypes.c_size_t),
            ("nonpaged_pool", ctypes.c_size_t),
            ("pagefile", ctypes.c_size_t),
            ("peak_pagefile", ctypes.c_size_t),
        ]

    current_process = ctypes.windll.kernel32.GetCurrentProcess
    current_process.restype = wintypes.HANDLE
    memory_info = ctypes.windll.psapi.GetProcessMemoryInfo
    memory_info.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD,
    ]
    memory_info.restype = wintypes.BOOL
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    if memory_info(current_process(), ctypes.byref(counters), counters.cb):
        return counters.peak_working_set
    return None


@dataclass
class _Summary:
    status: str = "failed"
    sample: dict | None = None
    lookup: dict | None = None
    ranking: dict | None = None
    failed_operation: str | None = None
    failure_type: str | None = None
    failure_summary: dict | None = None

    def as_dict(self) -> dict:
        return {
            **vars(self),
            "process_peak_working_set_bytes": _peak_working_set()
        }


def _verified_movies(records: list[dict]) -> list[dict]:
    columns = (
        "tconst", "primaryTitle", "originalTitle", "startYear", "titleType",
        "runtimeMinutes", "genres", "averageRating", "numVotes",
    )
    verified = []
    for row in records:
        title, year = _FILMS[row["tconst"]]
        identity = (
            title in {row["primaryTitle"], row["originalTitle"]}
            and row["startYear"] == year
            and row["titleType"] == "movie"
        )
        if not identity or any(row[key] is None for key in columns):
            raise DataValidationError(
                "Unexpected fields in an IMDb film sample."
            )
        verified.append({key: row[key] for key in columns})
    return verified


def run_local_smoke() -> dict:
    """Verify archive samples, four lookups, and the full-scan top ten."""
    if not Config.IMDB_LOCAL_TEST_ENABLED:
        return {
            "status": "skipped",
            "reason": "IMDB_LOCAL_TEST_ENABLED is false."
        }

    report = _Summary()
    operation = "sample"
    extractor = None
    try:
        extractor = IMDbExtractor()
        sample = extractor.inspect_dataset()
        report.sample = {
            "metadata": sample["metadata"],
            "datasets": {
                key: {
                    "dtypes": value["dtypes"],
                    "sample_records": len(value["records"]),
                }
                for key, value in sample["samples"].items()
            },
            "summary": sample["summary"],
        }
        if not all(value["sample_records"]
                   for value in report.sample["datasets"].values()):
            raise DataValidationError(
                "An IMDb sample contained no usable rows."
            )

        operation = "lookup"
        lookup = extractor.get_movies_by_imdb_ids(_FILMS)
        report.lookup = {
            "found_ids": lookup["found_ids"],
            "missing_ids": lookup["missing_ids"],
            "summary": lookup["summary"],
            "movies": _verified_movies(lookup["records"]),
        }

        operation = "ranking"
        top = extractor.get_top_rated_movies(
            limit=10, min_votes=100_000, title_types=["movie"]
        )
        columns = ["tconst", "primaryTitle", "averageRating", "numVotes"]
        rows = top.loc[:, columns].to_dict("records")
        ordering = [(-row["averageRating"], -row["numVotes"], row["tconst"])
                    for row in rows]
        if (
            not 0 < len(top) <= 10 or not top["tconst"].is_unique
            or not top["titleType"].eq("movie").all()
            or not top["numVotes"].ge(100_000).all()
            or ordering != sorted(ordering)
        ):
            raise DataValidationError("Unexpected IMDb ranking output.")
        report.ranking = {
            "results": rows,
            "summary": extractor.last_run.as_dict()
        }
        report.status = "partial" if lookup["missing_ids"] else "success"
    except (ExtractionError, DataValidationError, ConfigurationError) as error:
        report.failed_operation = operation
        report.failure_type = type(error).__name__
        if extractor is not None and extractor.last_run is not None:
            report.failure_summary = extractor.last_run.as_dict()
    return report.as_dict()


if __name__ == "__main__":
    outcome = run_local_smoke()
    print(json.dumps(outcome, ensure_ascii=True, allow_nan=False))
    sys.exit(0 if outcome["status"] in {"success", "skipped"} else 1)
