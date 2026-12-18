"""Stream official IMDb TSV archives into a bounded, replayable local selection."""

import gzip
import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from heapq import nlargest
from itertools import islice
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Iterator

from etl.config import Config
from etl.utils.exceptions import DataValidationError
from etl.utils.file_utils import RawJSONStore

HEADERS = {
    "title.ratings": "tconst averageRating numVotes",
    "title.basics": "tconst titleType primaryTitle originalTitle isAdult startYear "
                    "endYear runtimeMinutes genres",
    "title.crew": "tconst directors writers",
    "title.principals": "tconst ordering nconst category job characters",
    "name.basics": "nconst primaryName birthYear deathYear primaryProfession knownForTitles",
}
NULL = r"\N"
PERSON = re.compile(r"nm[0-9]{7,18}")
FILM = re.compile(r"tt[0-9]{7,18}")


def text(value: str) -> bool:
    return bool(value.strip()) and value != NULL and len(value) <= 512 and "\0" not in value


def _rows(root: Path, key: str, sought: set | dict | None = None) -> Iterator[list[str]]:
    """Filter by the first column before decoding tens of millions of rows."""
    columns = HEADERS[key].split()
    with gzip.open(root / (key + ".tsv.gz")) as stream:
        if stream.readline().decode().rstrip().split("\t") != columns:
            raise DataValidationError(f"Unexpected header: {key}")
        for line in stream:
            if sought is not None and line.partition(b"\t")[0] not in sought:
                continue
            fields = line.rstrip(b"\r\n").decode("utf8").split("\t")
            if len(fields) != len(columns):
                raise DataValidationError(f"Invalid columns: {key}")
            yield fields


def _select(root: Path, limit: int, albums: set[str]) -> dict:
    ratings = {}
    for tt, score, votes in _rows(root, "title.ratings"):
        if (FILM.fullmatch(tt) and votes.isdecimal() and 0 < int(votes) < 2**63
                and re.fullmatch(r"\d{1,2}(?:\.\d+)?", score) and 0 < float(score) <= 10):
            if tt.encode() in ratings:
                raise DataValidationError("Duplicate IMDb rating.")
            ratings[tt.encode()] = int(votes), float(score)

    def candidates() -> Iterator[tuple]:
        for tt, kind, title, original, adult, year, _, minutes, genres in _rows(
                root, "title.basics", ratings):
            if kind != "movie" or adult != "0" or not text(title):
                continue
            votes, score = ratings[tt.encode()]
            # Reserve space for verified soundtracks without excluding ordinary films.
            priority = votes + (20000 if tt in albums else 0)
            yield priority, votes, tt, title, original, year, minutes, genres, score

    selected = nlargest(limit, candidates())
    result = {}
    for _, votes, tt, title, original, year, minutes, genres, score in sorted(
            selected, key=lambda row: (-row[1], row[2])):
        if tt.encode() in result:
            raise DataValidationError("Duplicate IMDb title.")
        movie = dict(imdb_id=tt, title=title, adult=False,
                     ratings=dict(imdb_rating=score, imdb_vote_count=votes))
        if text(original):
            movie["original_title"] = original
        if year.isdecimal() and 0 < int(year) <= 9999:
            movie["release_year"] = int(year)
        if minutes.isdecimal() and 0 < int(minutes) < 2**31:
            movie["runtime_minutes"] = int(minutes)
        if text(genres):
            movie["genres"] = list(dict.fromkeys(g for g in genres.split(",") if text(g)))
            if not movie["genres"]:
                del movie["genres"]
        result[tt.encode()] = dict(movie=movie, credits=[])
    if not result:
        raise DataValidationError("No rated non-adult movies.")
    return result


def extract(root: Path, limit: int, albums: set[str], issues: Counter) -> Iterator[dict]:
    """Only explicit directors and actor/actress credits qualify. Skip missing names."""
    if type(limit) is not int or not 1 <= limit <= Config.IMDB_MAX_RESULT_LIMIT:
        raise DataValidationError("Invalid selection size.")
    films = _select(root, limit, albums)
    ids = set()
    for tt, directors, _ in _rows(root, "title.crew", films):
        for nm in directors.split(","):
            if PERSON.fullmatch(nm):
                ids.add(nm.encode())
                films[tt.encode()]["credits"].append(dict(imdb_id=nm, role="director"))
    for tt, order, nm, category, _, characters in _rows(root, "title.principals", films):
        if category not in ("actor", "actress"):
            continue
        if not PERSON.fullmatch(nm) or not order.isdecimal() or not 0 < int(order) < 2**31:
            issues["invalid_cast"] += 1
            continue
        credit = dict(imdb_id=nm, role="cast", cast_order=int(order))
        if characters != NULL:
            try:
                parts = json.loads(characters)
                if (isinstance(parts, list) and parts
                        and all(isinstance(p, str) and text(p) for p in parts)
                        and text(" / ".join(parts))):
                    credit["character"] = " / ".join(parts)
                else:
                    issues["invalid_character"] += 1
            except ValueError:
                issues["invalid_character"] += 1
        ids.add(nm.encode())
        films[tt.encode()]["credits"].append(credit)
    names = {}
    for nm, name, *_ in _rows(root, "name.basics", ids):
        if text(name):
            if nm in names and names[nm] != name:
                raise DataValidationError("Conflicting IMDb name.")
            names[nm] = name
    for entry in films.values():
        seen = {}
        valid = []
        for row in entry["credits"]:
            nm = row["imdb_id"]
            key = nm, row["role"]
            if nm not in names:
                issues["missing_name"] += 1
            elif key not in seen:
                valid.append(dict(row, name=names[nm]))
                seen[key] = valid[-1]
            else:
                issues["repeated_credit"] += 1
                previous = seen[key]
                character = row.get("character")
                if character:
                    parts = previous.get("character", "").split(" / ") + character.split(" / ")
                    merged = " / ".join(dict.fromkeys(filter(None, parts)))
                    if text(merged):
                        previous["character"] = merged
                    else:
                        issues["long_character"] += 1
        yield dict(movie=entry["movie"], credits=valid)


def _signature(root: Path, size: int, albums: set[str]) -> str:
    parts = ["imdb-v2", size, sorted(albums)]
    for key in HEADERS:
        info = RawJSONStore(root).resolve_path(key + ".tsv.gz").stat()
        parts.append((key, info.st_size, info.st_mtime_ns))
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def selection(limit: int, albums: set[str], *, root: Path = Config.IMDB_DATA_DIR,
              cache: Path = Config.PROCESSED_DATA_DIR) -> tuple[Path, dict]:
    """Publish only complete gzip files. Source or selection changes invalidate reuse."""
    if type(limit) is not int or not 1 <= limit <= Config.IMDB_MAX_RESULT_LIMIT:
        raise DataValidationError("Invalid selection size.")
    if root == Config.IMDB_DATA_DIR:
        RawJSONStore(Config.RAW_DATA_DIR).resolve_path("imdb")
    if cache == Config.PROCESSED_DATA_DIR:
        RawJSONStore(Config.DATA_DIR).resolve_path("processed")
    size = max(limit, 25000)
    token = _signature(root, size, albums)
    cache.mkdir(parents=True, exist_ok=True)
    path = RawJSONStore(cache).resolve_path(f"catalogue-{token}.jsonl.gz")
    if not path.exists():
        issues = Counter()
        with NamedTemporaryFile(dir=cache, delete=False) as temp:
            part = Path(temp.name)
        try:
            with gzip.open(part, "wt", encoding="utf8", compresslevel=2) as out:
                entries = extract(root, size, albums, issues)
                first = next(entries)
                header = dict(signature=token, at=datetime.now(UTC).isoformat(), issues=issues)
                out.write(json.dumps(header) + "\n")
                out.write(json.dumps(first, ensure_ascii=False) + "\n")
                for item in entries:
                    out.write(json.dumps(item, ensure_ascii=False) + "\n")
                out.write(json.dumps(dict(issues=issues)) + "\n")
            if _signature(root, size, albums) != token:
                raise DataValidationError("Archives changed during extraction.")
            part.replace(path)
        finally:
            part.unlink(missing_ok=True)
    with gzip.open(path, "rt", encoding="utf8") as stream:
        header = json.loads(next(stream))
        if header.get("signature") != token:
            raise DataValidationError("Selection mismatch.")
        count = 0
        for line in stream:
            count += 1
        if count < 2 or "issues" not in (footer := json.loads(line)):
            raise DataValidationError("Unfinished selection.")
    return path, dict(header, available=count - 1, issues=footer["issues"])


def read_selection(path: Path, limit: int) -> Iterator[dict]:
    with gzip.open(path, "rt", encoding="utf8") as stream:
        next(stream)
        for line in islice(stream, limit):
            row = json.loads(line)
            if "issues" not in row:
                yield row
