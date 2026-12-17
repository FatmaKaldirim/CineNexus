"""Role membership comes from verified film credits, not job titles on profiles."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from backend.listing import Page, listing
from backend.models import FilmCredit, Movie, Person, PersonDetail, Profile
from backend.queries import NameParams
from backend.storage import DB, one, related, resolve

router = APIRouter(tags=["Kişiler"])


def role_stages(role: str) -> list[dict]:
    """Group before joining so a performer with two roles appears once."""
    return [
        {"$match": {"role": role}},
        {"$group": {"_id": "$person_id"}},
        {"$lookup": {"from": "people", "localField": "_id",
                     "foreignField": "_id", "as": "profile"}},
        {"$unwind": "$profile"},
        {"$replaceRoot": {"newRoot": "$profile"}},
    ]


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
    return listing(db, "people", Person, params, stages=role_stages("cast"),
                   source="movie_credits")


@router.get("/actors/{person_id}", summary="Oyuncunun profilini ve oyunculuklarını getir")
def actor(person_id: str, db: DB) -> PersonDetail:
    return _profile(db, person_id, "cast")


@router.get("/directors", summary="Yönetmenleri listele")
def directors(db: DB, params: Annotated[NameParams, Query()]) -> Page[Person]:
    return listing(db, "people", Person, params, stages=role_stages("director"),
                   source="movie_credits")


@router.get("/directors/{person_id}", summary="Yönetmenin profilini ve yönettiği filmleri getir")
def director(person_id: str, db: DB) -> PersonDetail:
    return _profile(db, person_id, "director")


@router.get("/people/{person_id}", summary="Kişinin profilini ve tüm film görevlerini getir")
def person(person_id: str, db: DB) -> PersonDetail:
    return _profile(db, person_id, None)
