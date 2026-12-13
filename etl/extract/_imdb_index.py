"""Run-scoped, disk-backed identity and ratings indexes for IMDb chunks."""

import sqlite3
from collections.abc import Iterator, Sequence

import pandas as pd

_QUERY_BATCH = 900
_STRING = pd.StringDtype(storage="python")


class IMDbIndex:
    """Store identity fingerprints and rating fields, with a bounded cache."""

    def __init__(self, database: sqlite3.Connection) -> None:
        self._db = database
        database.executescript("""
            PRAGMA cache_size = -16384;
            PRAGMA journal_mode = OFF;
            PRAGMA synchronous = OFF;
            CREATE TABLE basics (
                tconst TEXT PRIMARY KEY, position INTEGER NOT NULL,
                hash_a INTEGER NOT NULL, hash_b INTEGER NOT NULL
            ) WITHOUT ROWID;
            CREATE TABLE ratings (
                tconst TEXT PRIMARY KEY, position INTEGER NOT NULL,
                hash_a INTEGER NOT NULL, hash_b INTEGER NOT NULL,
                rating REAL, votes INTEGER
            ) WITHOUT ROWID;
        """)

    def add(
        self, kind: str, raw: pd.DataFrame, ratings: pd.DataFrame | None = None
    ) -> tuple[pd.Series, int, int]:
        """Return the first-row mask and identical and conflicting repeats."""
        if raw.empty:
            return pd.Series(True, index=raw.index), 0, 0

        ids = raw["tconst"].tolist()
        positions = raw.index.tolist()
        # Two independent string hash keys retain identity checks without
        # copying the full title/genre content into the scratch database.
        hash_a = self._fingerprint(raw, "IMDb-left--check")
        hash_b = self._fingerprint(raw, "IMDb-right-check")
        rows = zip(ids, positions, hash_a, hash_b)
        changes_before = self._db.total_changes
        if ratings is None:
            self._db.executemany(
                "INSERT OR IGNORE INTO basics VALUES (?, ?, ?, ?)", rows
            )
        else:
            values = zip(
                ratings["averageRating"].to_numpy(dtype=object, na_value=None),
                ratings["numVotes"].to_numpy(dtype=object, na_value=None),
            )
            self._db.executemany(
                "INSERT OR IGNORE INTO ratings VALUES (?, ?, ?, ?, ?, ?)",
                ((*identity, *value) for identity, value in zip(rows, values)),
            )
        self._db.commit()
        if self._db.total_changes - changes_before == len(raw):
            return pd.Series(True, index=raw.index), 0, 0

        statement = (
            "SELECT tconst, position, hash_a, hash_b FROM basics"
            if kind == "basics"
            else "SELECT tconst, position, hash_a, hash_b FROM ratings"
        )
        previous = {
            key: (position, a, b) for key, position, a, b in
            self._fetch(statement, list(dict.fromkeys(ids)))
        }
        same = conflicts = 0
        keep = []
        for key, position, a, b in zip(ids, positions, hash_a, hash_b):
            first, first_a, first_b = previous[key]
            keep.append(first == position)
            if first != position:
                if (a, b) == (first_a, first_b):
                    same += 1
                else:
                    conflicts += 1
        return pd.Series(keep, index=raw.index), same, conflicts

    @staticmethod
    def _fingerprint(raw: pd.DataFrame, key: str) -> list[int]:
        hashes = pd.util.hash_pandas_object(raw, index=False, hash_key=key)
        return hashes.to_numpy().view("int64").tolist()

    def _fetch(self, statement: str, ids: Sequence[str]) -> Iterator[tuple]:
        for offset in range(0, len(ids), _QUERY_BATCH):
            batch = ids[offset:offset + _QUERY_BATCH]
            marks = ",".join("?" for _ in batch)
            yield from self._db.execute(
                f"{statement} WHERE tconst IN ({marks})", batch
            )

    def ratings_for(self, ids: Sequence[str]) -> pd.DataFrame:
        """Materialize only the ratings for the current Basics chunk."""
        keys, ratings, votes = [], [], []
        for key, value, count in self._fetch(
            "SELECT tconst, rating, votes FROM ratings", ids
        ):
            keys.append(key)
            ratings.append(value)
            votes.append(count)
        return pd.DataFrame({
            "tconst": pd.array(keys, dtype=_STRING),
            "averageRating": pd.array(ratings, dtype="Float64"),
            "numVotes": pd.array(votes, dtype="Int64"),
        })

    def ratings_without_basics(self) -> int:
        """Count rating keys absent from the scanned Basics scope."""
        cursor = self._db.execute("""
            SELECT COUNT(*) FROM ratings
            WHERE NOT EXISTS (
                SELECT 1 FROM basics WHERE basics.tconst = ratings.tconst
            )
        """)
        return cursor.fetchone()[0]

    def allocated_bytes(self) -> int:
        """Return the current temporary SQLite database allocation."""
        pages = self._db.execute("PRAGMA page_count").fetchone()[0]
        size = self._db.execute("PRAGMA page_size").fetchone()[0]
        return pages * size
