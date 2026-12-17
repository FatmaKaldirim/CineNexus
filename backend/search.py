"""Cross-collection lookup with deterministic ordering."""

from typing import Annotated

from fastapi import APIRouter, Query

from backend.listing import Page, paginate
from backend.models import Entity
from backend.queries import SEARCH_FIELDS, SearchParams, match_text
from backend.storage import DB

router = APIRouter(tags=["Keşif"])


class Hit(Entity):
    kind: str
    label: str


def _branch(name: str, q: str) -> list[dict]:
    return [
        {"$match": match_text(name, q)},
        {"$project": {"_id": 1, "wikidata_id": 1, "kind": {"$literal": name},
                      "label": "$" + SEARCH_FIELDS[name][0]}},
    ]


@router.get("/search", summary="Katalogda başlık, ad veya kaynak kimliği ara")
def search(db: DB, params: Annotated[SearchParams, Query()]) -> Page[Hit]:
    """Türkçe karakterler ve ASCII karşılıkları birlikte aranır."""
    first, *others = [params.kind] if params.kind else list(SEARCH_FIELDS)
    stages = _branch(first, params.q)
    for name in others:
        stages.append({"$unionWith": {"coll": name, "pipeline": _branch(name, params.q)}})
    return paginate(db, first, Hit, params, stages, {"label": 1, "kind": 1, "_id": 1})
