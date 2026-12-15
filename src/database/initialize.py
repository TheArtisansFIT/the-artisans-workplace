# Re-running this file creates missing collections and indexes, and refreshes
# validators on existing collections.

import os

from pymongo.errors import CollectionInvalid, OperationFailure
from dotenv import load_dotenv

load_dotenv()

try:
    # Imported as part of the ``database`` package.
    from . import collection
    from .connection import connect_database
    from .indexes import ensure_all_indexes
except ImportError:
    # Run directly as ``python src/database/initialize.py``.
    import collection
    from connection import connect_database
    from indexes import ensure_all_indexes


def create_collection(db, name, validator):
    schema = {"$jsonSchema": validator}
    try:
        db.create_collection(name, validator=schema)
    except CollectionInvalid:
        try:
            db.command("collMod", name, validator=schema)
        except OperationFailure as exc:
            raise RuntimeError(
                f"Could not update the validator for collection '{name}'. "
                "Existing documents may violate the new schema. Drop and "
                "recreate the development database, then rerun this script."
            ) from exc


if __name__ == "__main__":
    uri = (os.getenv("MONGODB_URI") or os.getenv("MONGO_URI") or "").strip()
    if not uri:
        raise RuntimeError("MongoDB is not configured. Set MONGODB_URI or MONGO_URI.")
    db = connect_database(uri, os.getenv("MONGO_DB_NAME", "splitnest"))

    if db.repayment_reports.find_one({"_id": {"$not": {"$type": "string"}}}, {"_id": 1}):
        raise RuntimeError("Migrate non-string repayment report IDs before initialization.")

    for name, value in vars(collection).items():
        if name.endswith("_validator"):
            cname = name.removesuffix("_validator")
            create_collection(db, cname, value)

    ensure_all_indexes(db)
