"""Role membership comes from verified film credits, not job titles on profiles."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from backend.listing import Page, listing
from backend.models import FilmCredit, Movie, Person, PersonDetail, Profile
from backend.queries import NameParams, match_text
from backend.storage import DB, TIMEOUT, one, related, resolve

router = APIRouter(tags=["Kişiler"])


def _by_role(db: DB, params: NameParams, role: str) -> Page[Person]:
    """Search names first, or read unique IDs from the covering credit index."""
    if params.q:
        stages = [
            {"$match": match_text("people", params.q)},
            {"$lookup": {"from": "movie_credits", "localField": "_id",
                         "foreignField": "person_id", "as": "matched",
                         "pipeline": [{"$match": {"role": role}}, {"$limit": 1},
                                      {"$project": {"_id": 1}}]}},
            {"$match": {"matched.0": {"$exists": True}}},
        ]
        return listing(db, "people", Person, params.model_copy(update={"q": None}),
                       stages=stages)
    ids = db["movie_credits"].distinct("person_id", {"role": role}, maxTimeMS=TIMEOUT)
    return listing(db, "people", Person, params, where={"_id": {"$in": ids}})


def _profile(db: DB, key: str, role: str | None) -> PersonDetail:
    person = one(db, "people", key, Profile)
    where = {"person_id": person["_id"]}
    if role:
        where["role"] = role
    rows, more = related(db, "movie_credits", where,
                         "movie_id", "role", "job", "department", "cast_order", "character")
    if role and not rows:
        raise HTTPException(404, "Bu görevde kişi bulunamadı.")
    films = resolve(db, "movies", {r["movie_id"] for r in rows}, Movie)
    return PersonDetail(**person, truncated=more, credits=[
        FilmCredit(**r, movie=films[r["movie_id"]]) for r in rows
    ])


@router.get("/actors", summary="Oyuncuları listele")
def actors(db: DB, params: Annotated[NameParams, Query()]) -> Page[Person]:
    return _by_role(db, params, "cast")


@router.get("/actors/{person_id}", summary="Oyuncunun profilini ve oyunculuklarını getir")
def actor(person_id: str, db: DB) -> PersonDetail:
    return _profile(db, person_id, "cast")


@router.get("/directors", summary="Yönetmenleri listele")
def directors(db: DB, params: Annotated[NameParams, Query()]) -> Page[Person]:
    return _by_role(db, params, "director")


@router.get("/directors/{person_id}", summary="Yönetmenin profilini ve yönettiği filmleri getir")
def director(person_id: str, db: DB) -> PersonDetail:
    return _profile(db, person_id, "director")


@router.get("/people/{person_id}", summary="Kişinin profilini ve tüm film görevlerini getir")
def person(person_id: str, db: DB) -> PersonDetail:
    return _profile(db, person_id, None)
