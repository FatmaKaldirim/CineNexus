"""Install only the project's expected schemas, without dropping user data."""

from pymongo.database import Database

from etl.load.mongodb_schema import validators
from etl.utils.exceptions import LoadError


def _legacy_people() -> dict:
    """The one previous project schema that can safely be widened in place."""
    rule = validators()["people"]
    schema = rule["$jsonSchema"]
    del schema["anyOf"]
    schema["required"].append("tmdb_id")
    return rule


def check_schemas(db: Database, *, install: bool = False) -> int:
    """Check every existing collection before making any additive changes."""
    rules = validators()
    found = {c["name"]: c for c in db.list_collections() if c["name"] in rules}
    pending = []
    for name, rule in rules.items():
        if name not in found:
            pending.append((name, "create"))
            continue
        item = found[name]
        opts = item.get("options", {})
        if (item["type"] != "collection" or opts.get("capped") or opts.get("timeseries")
                or opts.get("validationAction", "error") != "error"
                or opts.get("validationLevel", "strict") != "strict"):
            raise LoadError(f"Unexpected collection options: {name}")
        if not opts.get("validator"):
            if db[name].find_one({}, {"_id": 1}) is not None:
                raise LoadError(f"Unmanaged nonempty collection: {name}")
            pending.append((name, "collMod"))
        elif (install and name == "people" and opts["validator"] == _legacy_people()
              and db[name].find_one({"$nor": [rule]}, {"_id": 1}) is None):
            pending.append((name, "collMod"))
        elif opts["validator"] != rule:
            raise LoadError(f"Validator conflict: {name}")
    if pending and not install:
        raise LoadError("Missing schema. Run the schema installation first.")
    for name, operation in pending:
        db.command({operation: name, "validator": rules[name],
                    "validationLevel": "strict", "validationAction": "error"})
    return check_schemas(db) if pending else len(rules)
