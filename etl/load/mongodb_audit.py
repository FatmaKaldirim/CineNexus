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
            # Read only reference columns. A hash set avoids one server-side
            # lookup per credit and still counts every missing endpoint.
            target = db[REFERENCES[field]]
            ids = {row["_id"] for row in target.find({}, {"_id": 1}).batch_size(5000)}
            rows = collection.find({field: {"$exists": True}}, {field: 1, "_id": 0})
            for row in rows.batch_size(5000):
                values = row[field] if isinstance(row[field], list) else [row[field]]
                references += len(values)
                orphans += sum(key not in ids for key in values)
    if invalid or orphans:
        raise LoadError(f"Catalogue audit: invalid={invalid}, orphan={orphans}")
    return dict(collections=len(counts), documents=counts, references=references,
                orphans=orphans, invalid=invalid, indexes=indexes)
