"""Deterministic IMDb extraction tests using synthetic GZIP archives."""

import gzip
import json
import logging
import socket
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest

from etl.config import Config
from etl.extract import imdb_extractor as extractor_module
from etl.extract._imdb_dataset import BASICS_COLUMNS, RATINGS_COLUMNS, Dataset
from etl.extract.imdb_extractor import IMDbExtractor
from etl.utils.exceptions import (
    ConfigurationError,
    DataValidationError,
    ExtractionError,
)
from etl.utils.file_utils import RawJSONStore

_NA = r"\N"


def title(
    key: str, *, kind="movie", name="Örnek 東京 🎬", adult=0, year=2020,
    end=_NA, runtime=100, genres="Drama",
) -> tuple:
    return key, kind, name, name, adult, year, end, runtime, genres


def write_archive(path: Path, columns: tuple, rows: list[tuple]) -> None:
    with gzip.open(path, "wt", encoding="utf-8", newline="\n") as stream:
        stream.write("\t".join(columns) + "\n")
        for row in rows:
            stream.write("\t".join(map(str, row)) + "\n")


@pytest.fixture
def make_extractor(tmp_path: Path) -> Callable[..., IMDbExtractor]:
    def make(
        basics=None, ratings=None, *, chunk_size=2,
        basics_columns=BASICS_COLUMNS, ratings_columns=RATINGS_COLUMNS,
    ) -> IMDbExtractor:
        first = tmp_path / "title.basics.tsv.gz"
        second = tmp_path / "title.ratings.tsv.gz"
        if basics is None:
            basics = [
                title("tt0000001", name="NA", genres="Drama,Sci-Fi"),
                title("tt0000002", year=2021, genres="Action,Drama"),
                title("tt0000003", kind="short", year=2022, runtime=15),
                title("tt0000004", year=_NA, runtime=_NA, genres=_NA),
                title("tt0000005", adult=1),
                title("tt0000006", adult=_NA),
            ]
        if ratings is None:
            ratings = [
                ("tt0000001", 8.5, 12_000), ("tt0000002", 7.8, 5000),
                ("tt0000003", 6.4, 800), ("tt0000999", 5.5, 1000),
            ]
        write_archive(first, basics_columns, basics)
        write_archive(second, ratings_columns, ratings)
        return IMDbExtractor(first, second, chunk_size)
    return make


@pytest.fixture
def imdb(make_extractor: Callable[..., IMDbExtractor]) -> IMDbExtractor:
    return make_extractor()


def test_constructor_uses_configuration_without_io(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    basics = tmp_path / "missing-basics.gz"
    ratings = tmp_path / "missing-ratings.gz"
    monkeypatch.setattr(Config, "IMDB_BASICS_FILE", basics)
    monkeypatch.setattr(Config, "IMDB_RATINGS_FILE", ratings)
    monkeypatch.setattr(Config, "IMDB_CHUNK_SIZE", 15)
    monkeypatch.setattr(Config, "TMDB_ACCESS_TOKEN", "")
    monkeypatch.setattr(Config, "GOOGLE_BOOKS_API_KEY", "")
    opener = Mock(side_effect=AssertionError("Unwanted network call"))
    monkeypatch.setattr(socket.socket, "connect", opener)
    read_csv = Mock(side_effect=AssertionError("Premature data read"))
    monkeypatch.setattr(pd, "read_csv", read_csv)
    extractor = IMDbExtractor()
    assert extractor.basics_file == basics
    assert extractor.ratings_file == ratings
    assert extractor.chunk_size == 15 and extractor.last_run is None
    assert not basics.exists() and not ratings.exists()
    opener.assert_not_called()
    read_csv.assert_not_called()


@pytest.mark.parametrize("bad", [0, -1, True, 1.5, "5", 1_000_001])
def test_bad_chunk_size_fails_before_reads(bad: object) -> None:
    with pytest.raises(DataValidationError, match="chunk_size"):
        IMDbExtractor(chunk_size=bad)


@pytest.mark.parametrize(
    "path",
    ["https://example.test/a.gz", r"\\host\share\a.gz"]
)
def test_remote_paths_are_rejected(path: str) -> None:
    with pytest.raises(ConfigurationError):
        IMDbExtractor(basics_file=path)


def test_validate_headers_and_metadata(
    imdb: IMDbExtractor, monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert imdb.validate_files() == {
        "basics": BASICS_COLUMNS, "ratings": RATINGS_COLUMNS,
    }
    digest = Mock(return_value=Mock(hexdigest=lambda: "a" * 64))
    monkeypatch.setattr(extractor_module.hashlib, "file_digest", digest)
    details = imdb.get_dataset_info()
    assert details["datasets"]["basics"]["size_bytes"] == (
        imdb.basics_file.stat().st_size
    )
    assert details["datasets"]["ratings"]["modified_at"].endswith("+00:00")
    assert "sha256" not in details["datasets"]["basics"]
    first = imdb.get_dataset_info(include_sha256=True)
    second = imdb.get_dataset_info(include_sha256=True)
    assert first == second
    assert first["datasets"]["basics"]["sha256"] == "a" * 64
    assert digest.call_count == 2


def test_unexpected_columns_are_reported_and_not_loaded(
    make_extractor: Callable[..., IMDbExtractor],
) -> None:
    extractor = make_extractor(
        basics=[title("tt1") + ("extra value",)],
        basics_columns=BASICS_COLUMNS + ("extraColumn",),
    )
    info = extractor.get_dataset_info()
    assert info["datasets"]["basics"]["unexpected_columns"] == ["extraColumn"]
    assert next(
        extractor.iter_basics()
    ).columns.tolist() == list(BASICS_COLUMNS)


@pytest.mark.parametrize("kind", ["missing", "empty", "not-gzip", "truncated"])
def test_bad_archive(imdb: IMDbExtractor, kind: str) -> None:
    first = imdb.basics_file
    if kind == "missing":
        first.unlink()
    elif kind == "empty":
        first.write_bytes(b"")
    elif kind == "not-gzip":
        first.write_bytes(b"not gzip")
    else:
        first.write_bytes(first.read_bytes()[:15])
    with pytest.raises(ExtractionError, match="basics"):
        imdb.validate_files()


@pytest.mark.parametrize(
    ("columns", "rows", "error"),
    [
        (BASICS_COLUMNS, [], "no data"),
        (BASICS_COLUMNS[:-1], [title("tt1")[:-1]], "missing columns"),
        (
            BASICS_COLUMNS + ("genres",),
            [title("tt1") + ("Drama",)],
            "duplicate"
        ),
        (
            BASICS_COLUMNS + ("bad header",),
            [title("tt1") + ("foo",)],
            "column"
        ),
    ],
)
def test_bad_schema(
    make_extractor: Callable[..., IMDbExtractor], columns: tuple,
    rows: list[tuple], error: str,
) -> None:
    extractor = make_extractor(basics=rows, basics_columns=columns)
    with pytest.raises(DataValidationError, match=error):
        extractor.validate_files()


@pytest.mark.parametrize("last", [
    ("tt3", "movie", "short by several columns"),
    title("tt3") + ("extra-field",),
    title("tt3", name="embedded \x00 byte"),
    (),
])
def test_bad_row_after_valid_header_is_not_skipped(
    make_extractor: Callable[..., IMDbExtractor], last: tuple,
) -> None:
    extractor = make_extractor(basics=[title("tt1"), title("tt2"), last])
    extractor.validate_files()
    with pytest.raises(DataValidationError, match="IMDb basics"):
        list(extractor.iter_basics())
    assert extractor.last_run.status == "failed"


def test_late_invalid_encoding_and_gzip_trailer(imdb: IMDbExtractor) -> None:
    content = "\t".join(BASICS_COLUMNS).encode() + b"\n"
    content += "\t".join(map(str, title("tt1"))).encode("utf-8") + b"\n"
    bad = "\t".join(map(str, title("tt2", name="PLACEHOLDER"))).encode()
    imdb.basics_file.write_bytes(
        gzip.compress(content + bad.replace(b"PLACEHOLDER", b"\xff"))
    )
    imdb.validate_files()
    with pytest.raises(ExtractionError, match="UnicodeDecodeError"):
        list(imdb.iter_basics())
    compressed = gzip.compress(content)
    imdb.basics_file.write_bytes(compressed[:-5])
    with pytest.raises(ExtractionError, match="(GZIP|archive)"):
        list(imdb.iter_basics())


def test_zero_literal_na_and_nullable_types(imdb: IMDbExtractor) -> None:
    basics = pd.concat(imdb.iter_basics()).set_index("tconst")
    ratings = pd.concat(imdb.iter_ratings()).set_index("tconst")
    assert basics.index[0] == "tt0000001"
    assert basics.loc["tt0000001", "primaryTitle"] == "NA"
    assert basics.loc["tt0000002", "primaryTitle"] == "Örnek 東京 🎬"
    assert str(basics.dtypes["startYear"]) == "Int32"
    assert str(basics.dtypes["endYear"]) == "Int32"
    assert str(basics.dtypes["runtimeMinutes"]) == "Int64"
    assert str(basics.dtypes["isAdult"]) == "boolean"
    assert str(ratings.dtypes["averageRating"]) == "Float64"
    assert str(ratings.dtypes["numVotes"]) == "Int64"
    assert pd.isna(basics.loc["tt0000004", "startYear"])
    assert pd.isna(basics.loc["tt0000004", "runtimeMinutes"])
    assert pd.isna(basics.loc["tt0000004", "genres"])
    assert pd.isna(basics.loc["tt0000001", "endYear"])
    assert ratings.loc["tt0000001", "averageRating"] == 8.5
    assert ratings.loc["tt0000001", "numVotes"] == 12_000


@pytest.mark.parametrize("literal", ["NA", "N/A", "NULL", '"Quoted title"'])
def test_literal_source_strings_are_not_missing(
    make_extractor: Callable[..., IMDbExtractor], literal: str,
) -> None:
    extractor = make_extractor(basics=[title("tt1", name=literal)])
    assert extractor.get_movie_by_imdb_id("tt1")["primaryTitle"] == literal


@pytest.mark.parametrize(
    ("size", "expected"),
    [(1, [1, 1, 1, 1]), (2, [2, 2]), (3, [3, 1]), (10, [4])]
)
def test_exact_chunk_boundaries(
    make_extractor: Callable[
        ...,
        IMDbExtractor
    ], size: int, expected: list[int]
) -> None:
    extractor = make_extractor(
        basics=[title(f"tt{i}") for i in range(1, 5)], chunk_size=size
    )
    assert [len(frame) for frame in extractor.iter_basics()] == expected
    assert extractor.last_run.basics_complete
    assert extractor.last_run.basics_chunks == len(expected)


def test_iterator_closes_and_cleans_up_partial_sqlite_run(
    imdb: IMDbExtractor, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    monkeypatch.setattr(extractor_module.tempfile, "tempdir", str(tmp_path))
    before = set(tmp_path.iterdir())
    stream = imdb.iter_movies(limit=1)
    assert imdb.last_run is None
    with closing(stream):
        assert next(stream)["tconst"].tolist() == ["tt0000001"]
        assert any(path.name.startswith("cinenexus-imdb-index-")
                   for path in tmp_path.iterdir())
        assert imdb.last_run.basics_rows_read == 2
    assert imdb.last_run.status == "partial"
    assert imdb.last_run.ratings_complete and not imdb.last_run.basics_complete
    assert imdb.last_run.output_rows == 1
    assert set(tmp_path.iterdir()) == before


def test_movie_scope_excludes_adults_and_unknown_adult_status(
    imdb: IMDbExtractor,
) -> None:
    default = pd.concat(imdb.iter_movies())
    assert default["tconst"].tolist() == [
        "tt0000001",
        "tt0000002",
        "tt0000004"
    ]
    assert imdb.last_run.filtered == {
        "title_type": 1,
        "adult": 1,
        "adult_unknown": 1
    }
    expanded = pd.concat(imdb.iter_movies(
        title_types=["movie", "short"], include_adult=True
    ))
    assert expanded["tconst"].tolist() == [f"tt{i:07}" for i in range(1, 7)]


def test_empty_filtered_chunks_do_not_stop_processing(
    make_extractor: Callable[..., IMDbExtractor],
) -> None:
    extractor = make_extractor(
        basics=[
            title("tt1", kind="short"),
            title("tt2", adult=1),
            title("tt3")
        ],
        chunk_size=1,
    )
    assert [
        row["tconst"].tolist() for row in extractor.iter_movies()
    ] == [["tt3"]]
    assert extractor.last_run.basics_chunks == 3


def test_iter_titles_does_not_require_ratings(imdb: IMDbExtractor) -> None:
    imdb.ratings_file.unlink()
    ids = [item for chunk in imdb.iter_titles(title_types=["short"])
           for item in chunk["tconst"]]
    assert ids == ["tt0000003"]
    assert imdb.last_run.ratings_rows_read == 0
    assert imdb.last_run.status == "completed"


def test_join_keeps_unrated_and_counts_orphan_ratings(
    imdb: IMDbExtractor
) -> None:
    frame = pd.concat(imdb.iter_movies()).set_index("tconst")
    assert frame.loc["tt0000001", "averageRating"] == 8.5
    assert frame.loc["tt0000002", "numVotes"] == 5000
    assert pd.isna(frame.loc["tt0000004", "averageRating"])
    assert pd.isna(frame.loc["tt0000004", "numVotes"])
    report = imdb.last_run.as_dict()
    assert report["basics_rows_read"] == 6
    assert report["ratings_rows_read"] == 4
    assert report["matched_rating_rows"] == 2
    assert report["unmatched_rating_rows"] == 1
    assert report["ratings_without_basics"] == 1
    assert report["output_rows"] == 3 and report["status"] == "completed"
    assert report["chunks_processed"] == 5
    assert report["movie_rows"] == 3
    assert report["peak_chunk_dataframe_bytes"] > 0
    assert report["temporary_index_bytes"] > 0
    json.dumps(report, allow_nan=False)


def test_missing_and_invalid_ids_are_separated_and_never_joined(
    make_extractor: Callable[..., IMDbExtractor],
) -> None:
    extractor = make_extractor(
        basics=[title(_NA), title(""), title("nm00001"), title("tt0000042")],
        ratings=[(_NA, 9, 1), ("", 8, 14), ("00042", 8, 50)],
    )
    frames = list(extractor.iter_movies())
    assert len(frames) == 1
    assert frames[0]["tconst"].tolist() == ["tt0000042"]
    assert frames[0]["averageRating"].isna().all()
    assert extractor.last_run.quality["basics.tconst_missing"] == 1
    assert extractor.last_run.quality["basics.tconst_invalid"] == 2
    assert extractor.last_run.quality["ratings.tconst_missing"] == 1
    assert extractor.last_run.quality["ratings.tconst_invalid"] == 2


def test_duplicates_across_chunks_do_not_multiply_output(
    make_extractor: Callable[..., IMDbExtractor],
) -> None:
    first = title("tt1")
    extractor = make_extractor(
        basics=[first, title("tt2"), first],
        ratings=[("tt1", 8.5, 10), ("tt2", 7, 3), ("tt1", 8.5, 10)],
        chunk_size=1,
    )
    assert pd.concat(
        extractor.iter_movies()
    )["tconst"].tolist() == ["tt1", "tt2"]
    run = extractor.last_run
    assert run.duplicate_rows == 2
    assert run.quality["basics.duplicate_identical"] == 1
    assert run.quality["ratings.duplicate_identical"] == 1


@pytest.mark.parametrize("size", [1, 10])
@pytest.mark.parametrize("source", ["basics", "ratings"])
def test_conflicting_duplicates_fail_closed(
    make_extractor: Callable[..., IMDbExtractor], size: int, source: str,
) -> None:
    extractor = make_extractor(
        basics=(
            [
                title("tt1"),
                title("tt2"),
                title("tt1", name="Conflict", kind="short")
            ]
            if source == "basics" else [title("tt1")]
        ),
        ratings=(
            [("tt1", 7.0, 100), ("tt2", 8.0, 90), ("tt1", 8.0, 100)]
            if source == "ratings" else [("tt1", 7.0, 100)]
        ),
        chunk_size=size,
    )
    with pytest.raises(DataValidationError, match=f"{source}: conflicting"):
        list(extractor.iter_movies())
    assert extractor.last_run.status == "failed"
    assert extractor.last_run.quality[f"{source}.duplicate_conflicting"] == 1


def test_lookup_scans_each_archive_once_and_preserves_request_order(
    imdb: IMDbExtractor, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []
    original = Dataset.chunks

    def tracked(self, *args, **kwargs):
        calls.append(self.label)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Dataset, "chunks", tracked)
    result = imdb.get_movies_by_imdb_ids(
        ["tt0000004", "tt0000002", "tt0000004", "tt0000009"],
    )
    assert calls == ["ratings", "basics"]
    assert result["found_ids"] == ["tt0000004", "tt0000002"]
    assert result["missing_ids"] == ["tt0000009"]
    assert result["duplicate_query_ids"] == 1
    assert result["records"][0]["averageRating"] is None
    assert result["records"][0]["numVotes"] is None
    assert result["records"][1]["startYear"] == 2021
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("bad", [
    "nm0001", "0000001", "", "tt1x", "tt１２", "tt1\n",
    "https://www.imdb.com/title/tt1/", 42, None,
])
def test_invalid_lookup_id_does_not_read(
    imdb: IMDbExtractor, bad: object, monkeypatch: pytest.MonkeyPatch,
) -> None:
    read = Mock(side_effect=AssertionError("unexpected read"))
    monkeypatch.setattr(Dataset, "chunks", read)
    with pytest.raises(DataValidationError, match="identifier"):
        imdb.get_movie_by_imdb_id(bad)
    read.assert_not_called()


def test_lookup_cap_and_unrated_lookup(
    imdb: IMDbExtractor, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Config, "IMDB_MAX_LOOKUP_IDS", 2)
    with pytest.raises(DataValidationError, match="limit"):
        imdb.get_movies_by_imdb_ids(["tt1"] * 3)
    assert imdb.get_movie_by_imdb_id("tt0000099") is None
    assert imdb.get_movie_by_imdb_id("tt0000004")["endYear"] is None


def test_length_and_large_vote_count_are_preserved(
    make_extractor: Callable[..., IMDbExtractor],
) -> None:
    key = "tt000000000000000042"
    votes = 2**60 + 17
    extractor = make_extractor(
        basics=[title(key)], ratings=[(key, 8.1, votes)]
    )
    result = extractor.get_movie_by_imdb_id(key)
    assert result["tconst"] == key
    assert result["numVotes"] == votes


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({"min_rating": 8}, {"tt0000001"}),
        ({"max_rating": 8}, {"tt0000002"}),
        ({"min_votes": 6000}, {"tt0000001"}),
        ({"max_votes": 6000}, {"tt0000002"}),
        ({"start_year": 2021, "end_year": 2021}, {"tt0000002"}),
        ({"genres": ["Sci-Fi"]}, {"tt0000001"}),
        ({"genres": ["Sci-Fi", "Action"], "genre_mode": "ANY"},
         {"tt0000001", "tt0000002"}),
        ({"genres": ["Sci-Fi", "Drama"], "genre_mode": "ALL"}, {"tt0000001"}),
        ({"genres": ["Sci-Fi", "Action"], "genre_mode": "ALL"}, set()),
        ({"limit": 1}, {"tt0000001"}),
    ],
)
def test_filters(imdb: IMDbExtractor, filters: dict, expected: set) -> None:
    results = {
        key for frame in imdb.iter_movies(**filters) for key in frame["tconst"]
    }
    assert results == expected


@pytest.mark.parametrize(
    "options",
    [{"limit": 0}, {"limit": True}, {"min_rating": True}, {
        "min_rating": float("nan")
    },
     {"max_rating": float("inf")}, {"min_rating": 9, "max_rating": 7},
     {"min_votes": -1}, {"max_votes": 4.0}, {"min_votes": 99, "max_votes": 12},
     {"start_year": 2025, "end_year": 2020}, {"start_year": 0},
     {"title_types": []}, {"title_types": "movie"}, {"genres": ["Dram"]},
     {"genres": []}, {"genre_mode": "X"}, {"include_adult": 0}],
)
def test_bad_filters_raise_before_reading(
    imdb: IMDbExtractor,
    options: dict
) -> None:
    with pytest.raises(DataValidationError):
        imdb.iter_movies(**options)
    assert imdb.last_run is None


@pytest.mark.parametrize("size", [1, 2, 5])
def test_top_ranking_order_is_independent_of_chunks(
    make_extractor: Callable[..., IMDbExtractor], size: int,
) -> None:
    data = [
        title("tt3"),
        title("tt4"),
        title("tt9"),
        title("tt1"),
        title("tt2")
    ]
    ratings = [("tt1", 9, 1000), ("tt2", 9, 1000), ("tt3", 9, 800),
               ("tt4", 8.5, 9000)]
    extractor = make_extractor(basics=data, ratings=ratings, chunk_size=size)
    result = extractor.get_top_rated_movies(limit=3, min_votes=800)
    assert result["tconst"].tolist() == ["tt1", "tt2", "tt3"]
    assert extractor.last_run.output_rows == 3
    assert extractor.last_run.basics_rows_read == 5
    assert extractor.last_run.status == "completed"
    assert extractor.get_top_rated_movies(limit=3)["tconst"].tolist() == [
        "tt1", "tt2", "tt4",
    ]


def test_genres_match_exactly_and_preserve_unknown_source_tokens(
    make_extractor: Callable[..., IMDbExtractor],
) -> None:
    extractor = make_extractor(basics=[
        title("tt1", genres="DramaOther"), title("tt2", genres="Drama"),
    ])
    result = pd.concat(extractor.iter_movies(genres=["Drama"]))
    assert result["tconst"].tolist() == ["tt2"]
    assert extractor.last_run.quality["genres_unexpected"] == 1
    assert extractor.get_movie_by_imdb_id("tt1")["genres"] == "DramaOther"


def test_empty_top_frame_and_pandas_metadata_preserve_types(
    imdb: IMDbExtractor,
) -> None:
    top = imdb.get_top_rated_movies(min_votes=1_000_000)
    assert top.empty
    assert str(top.dtypes["numVotes"]) == "Int64"
    assert str(top.dtypes["averageRating"]) == "Float64"
    data = imdb.record_metadata(
        {"tconst": "tt1", "titleType": "movie", "startYear": pd.NA,
         "averageRating": float("nan")}
    )["data"]
    assert data["startYear"] is None and data["averageRating"] is None
    json.dumps(data, allow_nan=False)


def test_quality_differentiates_missing_invalid_and_suspicious(
    make_extractor: Callable[..., IMDbExtractor],
) -> None:
    basics = [
        title("tt1", year="bad", end=2020, runtime=-2, genres="Drama,Drama"),
        title("tt2", year=2040, end=2030, runtime=0, genres=""),
        title("tt3", year=_NA, end=_NA, runtime=_NA, genres=_NA, adult="bad"),
        title("tt4", year=2099, runtime=10_000_000, genres="UnknownGenre"),
    ]
    ratings = [
        ("tt1", "inf", -1), ("tt2", "NaN", 5.5),
        ("tt3", _NA, _NA), ("tt4", 10.1, 0),
    ]
    extractor = make_extractor(basics=basics, ratings=ratings)
    frame = pd.concat(
        extractor.iter_movies(include_adult=True)
    ).set_index("tconst")
    quality = extractor.last_run.quality
    assert quality["startYear_invalid"] == quality["startYear_missing"] == 1
    assert quality["end_before_start"] == 1
    assert quality[
        "runtimeMinutes_invalid"
    ] == quality["runtimeMinutes_zero"] == 1
    assert quality["runtimeMinutes_missing"] == 1
    assert quality["isAdult_invalid"] == 1
    assert quality["genres_repeated"] == quality["genres_empty"] == 1
    assert quality["genres_unexpected"] == quality["genres_missing"] == 1
    assert quality["averageRating_invalid"] == 3
    assert quality["numVotes_invalid"] == 2
    assert quality["numVotes_missing"] == 1
    assert frame["averageRating"].isna().all()
    assert frame.loc["tt2", "runtimeMinutes"] == 0
    assert frame.loc["tt4", "startYear"] == 2099
    assert frame.loc["tt4", "runtimeMinutes"] == 10_000_000
    assert frame.loc["tt4", "numVotes"] == 0
    assert pd.isna(frame.loc["tt3", "isAdult"])


def test_sample_is_bounded_and_metadata_is_json_ready(
    imdb: IMDbExtractor
) -> None:
    sample = imdb.inspect_dataset(sample_size=2)
    assert sample["summary"]["status"] == "partial"
    assert sample["summary"]["basics_rows_read"] == 2
    assert sample["summary"]["ratings_rows_read"] == 2
    assert sample["samples"]["basics"]["dtypes"]["isAdult"] == "boolean"
    row = imdb.get_movie_by_imdb_id("tt0000004")
    envelope = imdb.record_metadata(row, filters={"include_adult": False})
    assert envelope["source_id"] == "tt0000004"
    assert envelope["processed_at"].endswith("+00:00")
    assert envelope["dataset_files"] == [
        "title.basics.tsv.gz",
        "title.ratings.tsv.gz"
    ]
    encoded = json.dumps(envelope, allow_nan=False)
    assert '"averageRating": null' in encoded
    assert '"runtimeMinutes": null' in encoded


def test_explicit_sample_write_reuses_atomic_store(
    imdb: IMDbExtractor, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    record = imdb.get_movie_by_imdb_id("tt0000004")
    store = RawJSONStore(tmp_path / "derived")
    monkeypatch.setattr(Config, "ETL_BATCH_SIZE", 1)
    written = imdb.write_sample(store, "sample.json", [record])
    assert written.read_text(encoding="utf-8").find(
        '"averageRating": null'
    ) >= 0
    with pytest.raises(DataValidationError):
        imdb.write_sample(store, "../outside.json", [record])
    with pytest.raises(DataValidationError, match="ETL_BATCH_SIZE"):
        imdb.write_sample(store, "too-many.json", [record, record])
    assert not (tmp_path / "outside.json").exists()


def test_aggregated_logs_and_raw_file_immutability(
    imdb: IMDbExtractor, caplog: pytest.LogCaptureFixture,
) -> None:
    logger = logging.getLogger("etl")
    logger.addHandler(caplog.handler)
    originals = [
        path.read_bytes() for path in (imdb.basics_file, imdb.ratings_file)
    ]
    try:
        caplog.set_level(logging.DEBUG, logger="etl")
        imdb.validate_files()
        list(imdb.iter_movies())
        imdb.basics_file.parent.joinpath("other.gz").write_bytes(b"broken")
        broken = IMDbExtractor(
            imdb.basics_file.parent / "other.gz", imdb.ratings_file
        )
        with pytest.raises(ExtractionError):
            list(broken.iter_basics())
    finally:
        logger.removeHandler(caplog.handler)
    assert "Starting iter_movies" in caplog.text
    assert "Finished iter_movies status=completed" in caplog.text
    assert "chunk=1 rows_processed=2" in caplog.text
    assert "status=failed" in caplog.text
    assert "tt0000001" not in caplog.text
    assert "Örnek 東京" not in caplog.text
    assert [
        path.read_bytes() for path in (imdb.basics_file, imdb.ratings_file)
    ] == originals
