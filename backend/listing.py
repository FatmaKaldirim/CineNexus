"""Bounded server-side pages and exact totals from the same MongoDB pipeline."""

from typing import Generic

from pydantic import BaseModel
from pymongo.database import Database

from backend.queries import ListParams, Params, match_text
from backend.storage import TIMEOUT, T, fields


class Page(BaseModel, Generic[T]):
    items: list[T]
    page: int
    page_size: int
    total: int
    pages: int
    has_next: bool
    has_previous: bool


def paginate(db: Database, source: str, model: type[T], params: Params,
             stages: list[dict], order: dict) -> Page[T]:
    offset = (params.page - 1) * params.page_size
    pipeline = stages + [
        {"$sort": order},
        {"$facet": {
            "items": [{"$skip": offset}, {"$limit": params.page_size}, {"$project": fields(model)}],
            "counts": [{"$count": "n"}],
        }},
    ]
    rows = db[source].aggregate(pipeline, maxTimeMS=TIMEOUT)
    data = next(iter(rows))
    total = data["counts"][0]["n"] if data["counts"] else 0
    pages = (total + params.page_size - 1) // params.page_size
    return Page[model](items=data["items"], page=params.page, page_size=params.page_size,
                       total=total, pages=pages, has_next=params.page < pages,
                       has_previous=params.page > 1 and pages > 0)


def listing(db: Database, name: str, model: type[T], params: ListParams,
            *, stages: list[dict] | None = None, where: dict | None = None,
            source: str | None = None) -> Page[T]:
    pipeline = list(stages or [])
    filters = dict(where or {})
    if params.q:
        filters.update(match_text(name, params.q))
    if filters:
        pipeline.append({"$match": filters})
    key = params.sort
    if key == "featured" and name == "movies":
        pipeline.append({"$set": {"_featured": {"$in": [
            {"$ifNull": ["$tmdb_id", 0]}, [438631, 120, 238]]}}})
        return paginate(db, name, model, params, pipeline,
                        {"_featured": -1, "ratings.imdb_vote_count": -1, "_id": 1})
    if key in ("imdb_rating", "tmdb_rating", "imdb_vote_count"):
        key = "ratings." + key
    order = {}
    if key not in ("title", "name"):
        pipeline.append({"$set": {"_missing": {"$eq": [
            {"$ifNull": ["$" + key, None]}, None]}}})
        order["_missing"] = 1
    order[key] = -1 if params.order == "desc" else 1
    order["_id"] = 1
    return paginate(db, source or name, model, params, pipeline, order)
