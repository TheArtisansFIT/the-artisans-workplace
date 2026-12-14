# Re-running this file creates missing collections and indexes, and refreshes
# validators on existing collections.

import os

from pymongo.errors import CollectionInvalid, OperationFailure
from dotenv import load_dotenv

load_dotenv()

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
                "Review the existing data and database configuration before retrying."
            ) from exc

def ensure_index(collection, keys, *, name, **options):
    wanted = keys if isinstance(keys, list) else [(keys, 1)]
    for existing_name, spec in collection.index_information().items():
        if existing_name in {"_id_", name}:
            continue
        if spec.get("key") == wanted:
            collection.drop_index(existing_name)
    try:
        collection.create_index(keys, name=name, **options)
    except OperationFailure as exc:
        if getattr(exc, "code", None) not in {85, 86}:
            raise
        collection.drop_index(name)
        collection.create_index(keys, name=name, **options)

def initialize_repayment_report_indexes(reports):
    duplicate_pending = reports.aggregate([
        {"$match": {"status": "Pending"}},
        {"$group": {"_id": {"expense": "$expense_id", "debtor": "$debtor_id"}, "count": {"$sum": 1}}},
        {"$match": {"count": {"$gt": 1}}},
        {"$limit": 1},
    ])
    with duplicate_pending as cursor:
        if next(cursor, None) is not None:
            raise RuntimeError("Resolve duplicate pending repayment reports before initialization.")
    chronological = [("expense_id", 1), ("debtor_id", 1), ("created_at", 1)]
    for name, spec in reports.index_information().items():
        if spec.get("key") == chronological and spec.get("unique"):
            reports.drop_index(name)
    reports.create_index(chronological)
    reports.create_index([("debtor_id", 1), ("created_at", -1)])
    reports.create_index(
        [("expense_id", 1), ("debtor_id", 1)],
        name="uniq_pending_repayment_report",
        unique=True,
        partialFilterExpression={"status": "Pending"},
    )


if __name__ == "__main__":
    if __package__:
        from . import collection
        from .connection import connect_database
    else:
        import collection
        from connection import connect_database

    uri = (os.getenv("MONGODB_URI") or os.getenv("MONGO_URI") or "").strip()
    if not uri:
        raise RuntimeError("MongoDB is not configured. Set MONGODB_URI or MONGO_URI.")
    db = connect_database(uri, os.getenv("MONGO_DB_NAME", "splitnest"))

    if db.repayment_reports.find_one({"_id": {"$not": {"$type": "string"}}}, {"_id": 1}):
        raise RuntimeError("Migrate non-string repayment report IDs before initialization.")

    for name, value in vars(collection).items():
        if name.endswith("_validator"):
            cname = name.removesuffix("_validator")
            if cname in {"users", "groups", "expenses", "repayment_obligations", "expense_shares"}:
                invalid = db[cname].count_documents({"$nor": [{"$jsonSchema": value}]})
                if invalid:
                    raise RuntimeError(f"{cname}: {invalid} existing documents violate the target schema. Review before initialization.")

    for name, value in vars(collection).items():
        if name.endswith("_validator"):
            cname = name.removesuffix("_validator")
            create_collection(db, cname, value)

    db.users.create_index("email", unique=True)

    db.groups.create_index("creator_id")

    db.group_invitations.create_index("join_code", unique=True)
    db.group_invitations.create_index("group_id", unique=True)

    ensure_index(
        db.group_memberships,
        [("group_id", 1), ("user_id", 1)],
        name="uniq_active_membership",
        unique=True,
        partialFilterExpression={"status": "Active"},
    )
    db.group_memberships.create_index("user_id")

    db.expenses.create_index([("group_id", 1), ("created_at", 1)])
    db.expenses.create_index("creator_id")
    db.expense_shares.create_index([("expense_id", 1), ("participant_id", 1)], unique=True)

    db.repayment_obligations.create_index([("expense_id", 1), ("debtor_id", 1)], unique=True)
    db.repayment_obligations.create_index([("debtor_id", 1), ("status", 1)])

    initialize_repayment_report_indexes(db.repayment_reports)
