"""Opt-in, bounded Extract → Transform → Load. No effects on import."""

import argparse
import json
import re
from time import monotonic

from etl.load.catalogue import FILMS, acquire
from etl.load.mongodb_audit import audit
from etl.load.mongodb_connection import database
from etl.load.mongodb_indexes import check_indexes
from etl.load.mongodb_loader import load
from etl.load.mongodb_setup import check_schemas
from etl.utils.exceptions import CineNexusError
from etl.utils.logger import get_logger


def _film(value: str) -> tuple[int, str]:
    if not re.fullmatch(r"[1-9][0-9]{0,14}:Q[1-9][0-9]{0,17}", value):
        raise argparse.ArgumentTypeError("Expected a numeric TMDb ID and QID separated by ':'")
    mid, key = value.split(":")
    return int(mid), key


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--setup", action="store_true", help="Install local validators and indexes")
    action.add_argument("--check", action="store_true", help="Audit local MongoDB without writing")
    action.add_argument("--live", action="store_true", help="Query TMDb, Wikidata and local IMDb")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--limit", type=int, choices=range(1, len(FILMS) + 1))
    selection.add_argument("--movie", type=_film, action="append", metavar="TMDB:QID")
    parser.add_argument("--write", action="store_true", help="Commit eligible data locally")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Return nonzero on incomplete validation, setup or write. No raw errors."""
    parser = _parser()
    args = parser.parse_args(argv)
    if not args.live and (args.write or args.movie or args.limit):
        parser.error("--write, --limit and --movie require --live")
    hints = dict(args.movie) if args.movie else None
    if hints and (len(args.movie) != len(hints) or len(hints) > len(FILMS)
                  or len(set(hints.values())) != len(hints)):
        parser.error("Supply up to three distinct movie pairs.")
    start = monotonic()
    attempts = {"tmdb": 0, "wikidata": 0}
    stage = "setup" if args.setup else "check" if args.check else "extract"
    try:
        if args.setup:
            with database() as db:
                result = dict(collections=check_schemas(db, install=True),
                              indexes=check_indexes(db, install=True))
        elif args.check:
            with database() as db:
                result = audit(db)
        else:
            if args.write:
                stage = "preflight"
                with database() as db:
                    check_indexes(db)
            stage = "extract"
            sample = acquire(len(hints) if hints else args.limit or len(FILMS),
                             attempts, hints=hints)
            stage = "transform_load"
            if args.write:
                with database() as db:
                    result = load(sample, db, write=True)
                    stage = "verify"
                    result["audit"] = audit(db)
            else:
                result = load(sample)
    except (CineNexusError, OSError, KeyError, ValueError, TypeError, RuntimeError) as exc:
        get_logger(__name__).error("ETL failed stage=%s error=%s", stage, type(exc).__name__)
        output = dict(ok=False, stage=stage, error=type(exc).__name__, attempts=attempts)
        print(json.dumps(output))
        return 1
    print(json.dumps(dict(ok=True, attempts=attempts, elapsed=round(monotonic()-start, 3),
                          **result), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
