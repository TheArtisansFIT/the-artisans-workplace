# Re-running this file creates missing collections and indexes, and refreshes
# validators on existing collections.
# Run with: python -m database.initialize
# Or via Flask CLI: flask init-db

from pymongo.errors import CollectionInvalid, OperationFailure
from dotenv import load_dotenv
import logging
import sys
from pathlib import Path

# Add src to path for absolute imports
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv()

from database.connection import db, ping_server
import database.collection as collection

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_collection(name, validator):
    schema = {"$jsonSchema": validator}
    try:
        db.create_collection(name, validator=schema)
        logger.info("Created collection: %s", name)
    except CollectionInvalid:
        try:
            db.command("collMod", name, validator=schema)
            logger.info("Updated validator for collection: %s", name)
        except OperationFailure as exc:
            raise RuntimeError(
                f"Could not update the validator for collection '{name}'. "
                "Existing documents may violate the new schema. Drop and "
                "recreate the development database, then rerun this script."
            ) from exc


def ensure_index(collection, keys, *, name, **options):
    wanted = keys if isinstance(keys, list) else [(keys, 1)]
    for existing_name, spec in collection.index_information().items():
        if existing_name in {"_id_", name}:
            continue
        if spec.get("key") == wanted:
            collection.drop_index(existing_name)
            logger.info("Dropped legacy index %s on %s", existing_name, collection.name)
    try:
        collection.create_index(keys, name=name, **options)
        logger.info("Created index %s on %s", name, collection.name)
    except OperationFailure as exc:
        if getattr(exc, "code", None) not in {85, 86}:
            raise
        collection.drop_index(name)
        collection.create_index(keys, name=name, **options)
        logger.info("Recreated index %s on %s after option conflict", name, collection.name)


def init_database() -> None:
    """Initialize database collections and indexes. Idempotent and safe to rerun."""
    ping_server()
    logger.info("Connected to MongoDB")

    for name, value in vars(collection).items():
        if name.endswith("_validator"):
            cname = name.removesuffix("_validator")
            create_collection(cname, value)

    # Users
    ensure_index(db.users, "email", name="email_unique", unique=True)

    # Groups
    ensure_index(db.groups, "creator_id", name="creator_id")

    # Group invitations
    ensure_index(db.group_invitations, "join_code", name="join_code_unique", unique=True)
    ensure_index(db.group_invitations, "group_id", name="group_id_unique", unique=True)

    # Group memberships
    ensure_index(
        db.group_memberships,
        [("group_id", 1), ("user_id", 1)],
        name="uniq_active_membership",
        unique=True,
        partialFilterExpression={"status": "Active"},
    )
    ensure_index(db.group_memberships, "user_id", name="user_id")

    # Expenses
    ensure_index(db.expenses, [("group_id", 1), ("created_at", 1)], name="group_created")
    ensure_index(db.expenses, "creator_id", name="creator_id")

    # Repayment obligations
    ensure_index(
        db.repayment_obligations,
        [("expense_id", 1), ("debtor_id", 1)],
        name="expense_debtor_unique",
        unique=True,
    )
    ensure_index(
        db.repayment_obligations,
        [("debtor_id", 1), ("status", 1)],
        name="debtor_status",
    )

    # Repayment reports
    ensure_index(
        db.repayment_reports,
        [("expense_id", 1), ("debtor_id", 1), ("created_at", 1)],
        name="expense_debtor_created_unique",
        unique=True,
    )
    ensure_index(
        db.repayment_reports,
        [("debtor_id", 1), ("created_at", -1)],
        name="debtor_created_desc",
    )

    logger.info("Database initialization complete")


if __name__ == "__main__":
    init_database()
