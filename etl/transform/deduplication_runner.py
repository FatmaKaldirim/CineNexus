"""Run source-local duplicate analysis, offline unless --live is supplied."""

from etl.transform.cleaning_runner import main, run as sample
from etl.transform.deduplication import plan


def summary(source, category, frames, dry_run):
    return plan(frames, source, category, dry_run=dry_run).report


def run(source: str, category: str | None = None, **kwargs) -> dict:
    """Process available categories without persisting input rows."""
    return sample(source, category, summarize=summary, **kwargs)


if __name__ == "__main__":
    main(summary, "deduplication")
