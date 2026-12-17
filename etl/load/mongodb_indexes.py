"""Additive unique and traversal indexes for the CineNexus catalogue."""

from pymongo import IndexModel
from pymongo.database import Database

from etl.load.mongodb_setup import check_schemas
from etl.utils.exceptions import LoadError


def _index(fields: str, *, unique: bool = False, partial: dict | None = None) -> IndexModel:
    keys = [(field.lstrip("-"), -1 if field.startswith("-") else 1) for field in fields.split()]
    name = ("uq_" if unique else "ix_") + "_".join(field for field, _ in keys)
    options = dict(name=name, unique=True) if unique else dict(name=name)
    if partial:
        options["partialFilterExpression"] = partial
    return IndexModel(keys, **options)


def _unique(fields: str, *optional: str) -> IndexModel:
    return _index(fields, unique=True, partial={k: {"$exists": True} for k in optional})


def _aliases(*fields: str) -> list[IndexModel]:
    return [_unique(field, field) for field in fields]


def indexes() -> dict[str, list[IndexModel]]:
    """Optional aliases participate only when supplied. References can be shared."""
    links = [_unique("movie_id relation_type " + target, target) for target in (
        "soundtrack_id", "recording_id", "artist_id", "person_id", "composer_qid")]
    return {
        "movies": [*_aliases("tmdb_id", "imdb_id", "wikidata_id"),
                   _index("title"), _index("-release_year title")],
        "people": [_unique("tmdb_id"), *_aliases("imdb_id", "wikidata_id"), _index("name")],
        "movie_credits": [_unique("relationship_id"), _index("movie_id role cast_order"),
                          _index("person_id movie_id")],
        "books": [*_aliases("wikidata_id", "open_library_id"), _index("title")],
        "book_editions": [_unique("open_library_edition_id"), _index("book_id"), _index("isbn13")],
        "authors": [*_aliases("wikidata_id", "open_library_id"), _index("name")],
        "book_authorships": [_unique("book_id author_id"), _index("author_id book_id")],
        "movie_book_relations": [_unique("movie_id book_id"), _index("book_id movie_id")],
        "soundtracks": _aliases("wikidata_id", "musicbrainz_release_group_id"),
        "soundtrack_releases": [_unique("musicbrainz_release_id"), _index("soundtrack_id")],
        "artists": [_unique("musicbrainz_artist_id"), *_aliases("wikidata_id")],
        "recordings": [_unique("musicbrainz_recording_id"), _index("artist_ids")],
        "tracks": [_unique("release_id sequence"),
                   _unique("release_id disc_number track_number", "disc_number", "track_number"),
                   _index("recording_id")],
        "movie_soundtrack_relations": [*links, _index("movie_id relation_type"),
                                        _index("soundtrack_id movie_id")],
        "watch_providers": [_unique("provider_id")],
        "availability_observations": [
            _unique("movie_id region -observed_at"),
            _index("movie_id region", unique=True, partial={"current": True}),
        ],
        "movie_availability": [_unique("observation_id watch_provider_id access_type"),
                               _index("watch_provider_id access_type")],
        "etl_logs": [_unique("run_id"), _index("-observed_at")],
    }


def _same(actual: dict, desired: dict) -> bool:
    return (list(actual["key"].items()) == list(desired["key"].items())
            and actual.get("unique", False) == desired.get("unique", False)
            and actual.get("partialFilterExpression") == desired.get("partialFilterExpression")
            and not any(actual.get(key) for key in ("sparse", "hidden", "collation"))
            and "expireAfterSeconds" not in actual)


def check_indexes(db: Database, *, install: bool = False) -> dict:
    """Refuse incompatible definitions. Never drop or replace an existing index."""
    check_schemas(db)
    count = unique = 0
    pending = {}
    for name, models in indexes().items():
        current = db[name].index_information()
        for model in models:
            spec = model.document
            count += 1
            unique += int(spec.get("unique", False))
            if spec["name"] in current:
                info = current[spec["name"]]
                if not _same(dict(info, key=dict(info["key"])), spec):
                    raise LoadError(f"Index conflict: {name}")
            elif any(list(index["key"]) == list(spec["key"].items()) for index in current.values()):
                raise LoadError(f"Unmanaged index: {name}")
            else:
                pending.setdefault(name, []).append(model)
    if pending and not install:
        raise LoadError("Required indexes missing.")
    for name, models in pending.items():
        db[name].create_indexes(models)
    if pending:
        return check_indexes(db)
    return dict(managed=count, unique=unique)
