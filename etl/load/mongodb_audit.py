"""Read-only catalogue audit. Return counts only, never sample documents."""

from pymongo.database import Database

from etl.load.mongodb_indexes import check_indexes
from etl.load.mongodb_schema import REFERENCES, validators
from etl.utils.exceptions import LoadError


def audit(db: Database) -> dict:
    """Verify server validators, managed index definitions and reference endpoints."""
    indexes = check_indexes(db)
    counts = {}
    references = orphans = invalid = 0
    for name, rule in validators().items():
        collection = db[name]
        counts[name] = collection.count_documents({})
        if not counts[name]:
            continue
        invalid += collection.count_documents({"$nor": [rule]})
        for field in rule["$jsonSchema"]["properties"].keys() & REFERENCES.keys():
            result = collection.aggregate([
                {"$match": {field: {"$exists": True}}},
                {"$project": {field: 1}},
                {"$unwind": "$" + field},
                {"$lookup": {"from": REFERENCES[field], "localField": field,
                             "foreignField": "_id", "as": "target"}},
                {"$group": {"_id": None, "total": {"$sum": 1},
                            "missing": {"$sum": {"$cond": [
                                {"$eq": [{"$size": "$target"}, 1]}, 0, 1]}}}},
            ])
            for group in result:
                references += group["total"]
                orphans += group["missing"]
    if invalid or orphans:
        raise LoadError(f"Catalogue audit: invalid={invalid}, orphan={orphans}")
    return dict(collections=len(counts), documents=counts, references=references,
                orphans=orphans, invalid=invalid, indexes=indexes)
