"""Run an offline IMDb sample or validate the local TMDb sample with IMDb."""

import argparse

from etl.extract.imdb_extractor import IMDbExtractor
from etl.transform.matching_runner import local_movies, publish, run as catalogue
from etl.transform.merging import merge_movies
from etl.transform.validation import validate

SAMPLE = ("tt0816692", "tt1375666", "tt1160419", "tt0468569", "tt0068646",
          "tt0111161", "tt0172495", "tt0120737", "tt0133093", "tt0137523")


def run(source: str = "imdb", limit: int = 10, *, extractor=None) -> dict:
    """Return only counts and rule names. Account for absent and excluded rows."""
    if source not in ("imdb", "local") or type(limit) is not int or not 1 <= limit <= 10:
        raise ValueError("Invalid source or sample size")
    if source == "imdb":
        data = (extractor or IMDbExtractor()).get_movies_by_imdb_ids(SAMPLE[:limit])
        batch = merge_movies([], data["records"], include_imdb=True)
        expected = limit
    else:
        rows = local_movies(limit)
        batch = catalogue(rows, extractor=extractor)
        expected = len(rows)
    report = validate(batch["movies"])["report"]
    report.update(source=source, requested=expected, excluded=len(batch["review"]),
                  actual=len(batch["movies"]))
    if report["excluded"] or report["actual"] != expected:
        report.update(state="blocked", ready=False)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("imdb", "local"), default="imdb")
    parser.add_argument("--limit", type=int, choices=range(1, 11), default=10)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    publish(run(args.source, args.limit), args, "validation")


if __name__ == "__main__":
    main()
