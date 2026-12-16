"""Aggregate normalization evidence without persisting source records."""

from collections import Counter
from datetime import UTC, datetime

from etl.transform.cleaning_runner import main, run as sample
from etl.transform.normalization import normalize


def summary(source, category, frames, dry_run):
    """Combine per-field counts and preserve observed input dtype differences."""
    fields, counts = {}, Counter()
    rows = peak = before = 0
    seconds = 0.0
    for frame in frames:
        part = normalize(frame, source, category, dry_run=dry_run).report
        rows += part["rows_before"]
        counts.update(part["counts"])
        seconds += part["seconds"]
        peak = max(peak, part["bytes_after"])
        before = max(before, part["bytes_before"])
        for path, data in part["fields"].items():
            field = fields.setdefault(path, dict(data, before=[], outcomes=Counter()))
            if data["before"] not in field["before"]:
                field["before"].append(data["before"])
            field["outcomes"].update(data["outcomes"])
    # An optional path can be present in only some chunks. Count absent rows once.
    for field in fields.values():
        totals = field["outcomes"]
        absent = rows - sum(totals[k] for k in ("success", "missing", "failed"))
        if absent:
            totals["missing"] += absent
            counts["missing"] += absent
    return dict(source=source, category=category, utc=datetime.now(UTC).isoformat(),
                dry_run=dry_run, fields=fields, counts=dict(counts), rows_before=rows,
                rows_after=rows, max_chunk_bytes=peak, max_input_bytes=before,
                seconds=round(seconds, 6), failed=counts["failed"], success=counts["success"])


def run(source: str, category: str | None = None, **kwargs) -> dict:
    """Local data first, explicit --live fallback only."""
    return sample(source, category, summarize=summary, **kwargs)


if __name__ == "__main__":
    main(summary, "normalization")
