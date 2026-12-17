"""Movie cards and resolved movie details."""

from typing import Annotated

from fastapi import APIRouter, Query

from backend.listing import Page, listing
from backend.models import (
    Album, Artist, Book, Credit, FilmInfo, Movie, MovieDetail, MusicLink, Person, Recording,
)
from backend.queries import MovieParams
from backend.storage import DB, one, related, resolve

router = APIRouter(prefix="/movies", tags=["Filmler"])


@router.get("", summary="Filmleri listele")
def movies(db: DB, params: Annotated[MovieParams, Query()]) -> Page[Movie]:
    """Kimlik filtreleri aynı filmdeki görevleri birlikte sınar. Eksik değerler sona alınır."""
    stages = [{"$match": params.filters()}]
    for selector, role in ((params.director_id, "director"), (params.actor_id, "cast")):
        if not selector:
            continue
        profile = one(db, "people", selector, Person)
        stages.extend([
            {"$lookup": {"from": "movie_credits", "localField": "_id", "foreignField": "movie_id",
                         "pipeline": [{"$match": {"role": role, "person_id": profile["_id"]}},
                                      {"$limit": 1}], "as": "_credit"}},
            {"$match": {"_credit.0": {"$exists": True}}},
        ])
    return listing(db, "movies", Movie, params, stages=stages)


TARGETS = {
    "soundtrack": ("soundtracks", Album),
    "recording": ("recordings", Recording),
    "person": ("people", Person),
    "artist": ("artists", Artist),
}


def _music(db: DB, rows: list[dict]) -> list[MusicLink]:
    targets = {}
    for key, (collection, model) in TARGETS.items():
        ids = {row[key + "_id"] for row in rows if key + "_id" in row}
        targets[key] = resolve(db, collection, ids, model)
    return [
        MusicLink(relation_type=row["relation_type"], composer_qid=row.get("composer_qid"),
                  **{key: index[row[key + "_id"]] for key, index in targets.items()
                     if key + "_id" in row})
        for row in rows
    ]


@router.get("/{movie_id}", summary="Filmi, görevleri, uyarlamaları ve müzik ilişkilerini getir")
def movie_detail(movie_id: str, db: DB) -> MovieDetail:
    """MongoDB ObjectId, TMDb numarası, IMDb tt kimliği veya Wikidata QID kullanın."""
    film = one(db, "movies", movie_id, FilmInfo)
    where = {"movie_id": film["_id"]}
    credits, more_cast = related(db, "movie_credits", where, "person_id", "role", "character",
                                 "job", "department", "cast_order", order="cast_order")
    people = resolve(db, "people", {c["person_id"] for c in credits}, Person)
    links, more_books = related(db, "movie_book_relations", where, "book_id")
    books = resolve(db, "books", {r["book_id"] for r in links}, Book)
    music, more_music = related(db, "movie_soundtrack_relations", where, "relation_type",
                                "composer_qid", *(key + "_id" for key in TARGETS))
    return MovieDetail(
        **film, credits=[Credit(**c, person=people[c["person_id"]]) for c in credits],
        books=[books[r["book_id"]] for r in links], music=_music(db, music),
        truncated=more_cast or more_books or more_music,
    )
