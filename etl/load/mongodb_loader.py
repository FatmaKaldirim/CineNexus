"""Explicit write boundary for a small, verified Wikidata projection."""

from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from bson import ObjectId
from pymongo.database import Database

from etl.load.catalogue import Sample
from etl.load.mongodb_indexes import check_indexes
from etl.load.mongodb_schema import validators
from etl.load.projection import prepare
from etl.utils.exceptions import LoadError


def _validate_documents(db: Database, rows: list[tuple]) -> None:
    """Check the whole batch with the server's matcher before writing anything."""
    groups = defaultdict(list)
    for name, doc, _ in rows:
        groups[name].append(doc)
    rules = validators()
    for name, documents in groups.items():
        invalid = db.aggregate([
            {"$documents": {"$literal": documents}},
            {"$match": {"$nor": [rules[name]]}},
            {"$limit": 1}, {"$project": {"_id": 1}},
        ])
        if next(invalid, None) is not None:
            raise LoadError(f"Batch failed BSON validation: {name}")


def _summary(report: dict) -> dict:
    return dict(_id=ObjectId(), run_id=uuid4().hex, stage="validation",
                observed_at=datetime.fromisoformat(report["utc"]),
                **{k: report[k] for k in ("state", "ready", "checked", "clean",
                                          "review", "rejected", "severity")})


def _millis(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(microsecond=value.microsecond // 1000 * 1000)


def _changes(data: dict, old: dict, observed: datetime, now: datetime) -> dict:
    """Preserve omitted fields and refuse stale or identity-changing updates."""
    changed = {k: v for k, v in data.items() if old.get(k) != v}
    if not changed:
        return {}
    mutable = {"title", "name", "first_publish_year", "kind"}
    if any(field in old and field not in mutable for field in changed):
        raise LoadError("Cannot reassign an existing identity or relationship.")
    if not old.get("fetched_at") or observed <= old["fetched_at"]:
        raise LoadError("Refusing stale or conflicting data.")
    return dict(changed, fetched_at=observed,
                updated_at=max(now, old["updated_at"] + timedelta(milliseconds=1)))


def load(sample: Sample, db: Database | None = None, *, write: bool = False) -> dict:
    """No database operations by default. The caller retains ownership of db."""
    if write is not True and write is not False:
        raise LoadError("Explicit boolean write mode required.")
    if write:
        if db is None or db.name != "cinenexus":
            raise LoadError("A local CineNexus connection is required.")
        check_indexes(db)
    plan, report = prepare(sample, db if write else None)
    counts = Counter(name for name, _ in plan.rows)
    result = dict(state=report["state"], checked=report["checked"], planned=dict(counts),
                  written=False, inserted=0, updated=0, unchanged=0)
    if not write:
        return result
    now = _millis(datetime.now(UTC))
    observed = _millis(plan.observed)
    if observed > now:
        raise LoadError("Refusing a future observation.")
    rows = []
    for (name, _), (data, old, key) in plan.rows.items():
        if old:
            changes = _changes(data, old, observed, now)
            if not changes:
                result["unchanged"] += 1
                continue
            doc = old | changes
            query = dict(key, _id=old["_id"], updated_at=old["updated_at"],
                         fetched_at=old["fetched_at"], sources=old["sources"])
            update = {"$set": changes}
        else:
            doc = dict(data, created_at=now, updated_at=now, fetched_at=observed)
            if name == "movie_book_relations":
                doc["verified_at"] = now
            query = dict(key, _id=data["_id"])
            update = {"$setOnInsert": doc}
        rows.append((name, doc, (query, update)))
    summary = _summary(report)
    _validate_documents(db, rows + [("etl_logs", summary, None)])
    for name, doc, (query, update) in rows:
        insert = "$setOnInsert" in update
        outcome = db[name].update_one(query, update, upsert=insert)
        if insert:
            if outcome.upserted_id != doc["_id"]:
                raise LoadError("Concurrent insert. Recheck and replay the batch.")
            result["inserted"] += 1
        else:
            if outcome.modified_count != 1:
                raise LoadError("Concurrent update. Recheck and replay the batch.")
            result["updated"] += 1
    db.etl_logs.insert_one(summary)
    return dict(result, written=True, run_id=summary["run_id"])
