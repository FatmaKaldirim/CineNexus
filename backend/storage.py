"""Request-scoped access to a shared, application-owned local database."""

import re
from typing import Annotated, TypeVar

from bson import ObjectId

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel
from pymongo.database import Database


def get_db(request: Request) -> Database:
    """Endpoints run in the synchronous worker pool and share MongoClient."""
    return request.app.state.db


DB = Annotated[Database, Depends(get_db)]


def fields(model: type) -> dict[str, int]:
    """Use explicit public fields when retrieving documents."""
    return {spec.validation_alias or name: 1 for name, spec in model.model_fields.items()}


T = TypeVar("T", bound=BaseModel)
PREVIEW = 100
TIMEOUT = 4000


def identity(value: str, collection: str) -> dict:
    """ObjectId, Wikidata QID or the appropriate movie/person external ID."""
    if ObjectId.is_valid(value):
        return {"_id": ObjectId(value)}
    if re.fullmatch("Q[1-9][0-9]{0,17}", value):
        return {"wikidata_id": value}
    if collection in {"movies", "people"}:
        if re.fullmatch("[1-9][0-9]{0,17}", value):
            return {"tmdb_id": int(value)}
        prefix = "tt" if collection == "movies" else "nm"
        if re.fullmatch(prefix + "[0-9]{7,18}", value):
            return {"imdb_id": value}
    raise HTTPException(422, "Geçersiz kayıt kimliği.")


def one(db: Database, name: str, selector: str, model: type[T]) -> dict:
    row = db[name].find_one(identity(selector, name), fields(model), max_time_ms=TIMEOUT)
    if row is None:
        raise HTTPException(404, "Kayıt bulunamadı.")
    if not isinstance(row.get("_id"), ObjectId):
        raise HTTPException(500, "Geçersiz katalog kimliği.")
    return row


def related(db: Database, name: str, where: dict, *keys: str,
            order: str | None = None) -> tuple[list[dict], bool]:
    """Bound embedded previews. Never return an arbitrarily large credit list."""
    sort = [(order, 1)] if order else []
    projection = dict.fromkeys(keys, 1)
    cursor = db[name].find(where, projection, max_time_ms=TIMEOUT)
    rows = list(cursor.sort(sort + [("_id", 1)]).limit(PREVIEW + 1))
    return rows[:PREVIEW], len(rows) > PREVIEW


def resolve(db: Database, collection: str, keys: set[ObjectId], model: type[T]) -> dict[ObjectId, T]:
    """Resolve a whole page of references in one round trip, preserving caller order."""
    if not keys:
        return {}
    rows = db[collection].find({"_id": {"$in": list(keys)}}, fields(model), max_time_ms=TIMEOUT)
    result = {row["_id"]: model.model_validate(row) for row in rows}
    if result.keys() != keys:
        raise HTTPException(500, "Eksik katalog bağlantısı.")
    return result
