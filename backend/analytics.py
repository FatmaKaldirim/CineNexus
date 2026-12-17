"""Small catalogue summaries. Missing observations never become zero-valued ratings."""

from fastapi import APIRouter, Query
from pydantic import BaseModel

from backend.storage import DB, TIMEOUT

router = APIRouter(prefix="/analytics", tags=["Analiz"])


class Overview(BaseModel):
    movies: int
    people: int
    books: int
    authors: int
    soundtracks: int
    artists: int
    adapted_movies: int
    movies_with_album: int


def _distinct_movies(db: DB, name: str, where: dict) -> int:
    rows = db[name].aggregate([
        {"$match": where}, {"$group": {"_id": "$movie_id"}}, {"$count": "total"},
    ], maxTimeMS=TIMEOUT)
    return next(iter(rows), {}).get("total", 0)


@router.get("/overview", summary="Katalog ve bağlantı sayılarını getir")
def overview(db: DB) -> Overview:
    """Uyarlamaları ve albüm bağlantılarını film başına bir kez sayar."""
    counts = {name: db[name].count_documents({}, maxTimeMS=TIMEOUT)
              for name in ("movies", "people", "books", "authors", "soundtracks", "artists")}
    return Overview(**counts,
                    adapted_movies=_distinct_movies(db, "movie_book_relations", {}),
                    movies_with_album=_distinct_movies(db, "movie_soundtrack_relations",
                                                   {"relation_type": "album"}))


class Bucket(BaseModel):
    value: str | int
    movies: int


class Distribution(BaseModel):
    total_movies: int
    missing: int
    groups: list[Bucket]
    truncated: bool


def _group(db: DB, key: str, limit: int) -> Distribution:
    array = key == "genres"
    condition = {"genres.0": {"$exists": True}} if array else {key: {"$type": "number"}}
    groups = [{"$match": condition}]
    if array:
        groups.append({"$unwind": "$genres"})
    groups.extend([
        {"$group": {"_id": "$" + key, "movies": {"$sum": 1}}},
        {"$sort": {"movies": -1, "_id": 1} if array else {"_id": 1}},
        {"$limit": limit + 1},
    ])
    rows = db["movies"].aggregate([{"$facet": {
        "total": [{"$count": "n"}],
        "known": [{"$match": condition}, {"$count": "n"}],
        "groups": groups,
    }}], maxTimeMS=TIMEOUT)
    data = next(iter(rows))
    total = data["total"][0]["n"] if data["total"] else 0
    known = data["known"][0]["n"] if data["known"] else 0
    return Distribution(total_movies=total, missing=total - known,
                        groups=[Bucket(value=r["_id"], movies=r["movies"])
                                for r in data["groups"][:limit]],
                        truncated=len(data["groups"]) > limit)


@router.get("/years", summary="Filmleri vizyon yılına göre say")
def years(db: DB, limit: int = Query(100, ge=1, le=250)) -> Distribution:
    return _group(db, "release_year", limit)


@router.get("/genres", summary="Filmleri türlerine göre say")
def genres(db: DB, limit: int = Query(100, ge=1, le=250)) -> Distribution:
    """Bir film birden çok türde sayılabilir."""
    return _group(db, "genres", limit)


class RatingStats(BaseModel):
    rated: int
    missing: int
    average: float | None


class RatingSummary(BaseModel):
    imdb: RatingStats
    tmdb: RatingStats


@router.get("/ratings", summary="Kaynaklara göre ortalama puanı ve örneklem büyüklüğünü getir")
def ratings(db: DB) -> RatingSummary:
    """Her film eşit ağırlıktadır. Hiç puan yoksa ortalama null döner."""
    group = {"_id": None, "total": {"$sum": 1}}
    for source in ("imdb", "tmdb"):
        field = f"$ratings.{source}_rating"
        group[source] = {"$avg": field}
        group[source + "_n"] = {"$sum": {"$cond": [{"$isNumber": field}, 1, 0]}}
    rows = db["movies"].aggregate([{"$group": group}], maxTimeMS=TIMEOUT)
    data = next(iter(rows), {})
    stats = {}
    for source in ("imdb", "tmdb"):
        n = data.get(source + "_n", 0)
        stats[source] = RatingStats(rated=n, missing=data.get("total", 0) - n,
                                   average=data.get(source))
    return RatingSummary(**stats)
