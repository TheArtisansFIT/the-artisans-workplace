# Re-running this file creates missing collections and indexes, refreshes
# validators on existing collections, and optionally seeds demo/test accounts.

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from pymongo.errors import CollectionInvalid, OperationFailure
from werkzeug.security import generate_password_hash

load_dotenv()

# Ensure ``src`` is importable when run directly as
# ``python src/database/initialize.py``.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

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


DEMO_MEMBER_SINCE = "2026-10-20"

# Single source of truth for all demo/test account definitions.
# Bank details are present only for the accounts that require them (Minh,
# Alice, Bob). Charlie, David, and the duplicate-registration fixture
# intentionally have no bank details.
SEED_USERS: list[dict] = [
    {
        "id": "minh",
        "displayName": "Minh",
        "email": "minh.le@example.com",
        "password": "password123",
        "memberSince": DEMO_MEMBER_SINCE,
        "bankName": "Vietcombank",
        "accountNumber": "0123456789",
        "accountHolder": "LE QUANG MINH",
    },
    {
        "id": "alice",
        "displayName": "Alice Nguyen",
        "email": "alice.nguyen@example.com",
        "password": "SecurePass123",
        "memberSince": DEMO_MEMBER_SINCE,
        "bankName": "Vietcombank",
        "accountNumber": "0987654321",
        "accountHolder": "NGUYEN THI ALICE",
    },
    {
        "id": "bob",
        "displayName": "Bob Tran",
        "email": "bob@example.com",
        "password": "Demo123",
        "memberSince": DEMO_MEMBER_SINCE,
        "bankName": "Techcombank",
        "accountNumber": "1903555666777",
        "accountHolder": "TRAN VAN BOB",
    },
    {
        "id": "charlie",
        "displayName": "Charlie Le",
        "email": "charlie@example.com",
        "password": "Demo123",
        "memberSince": DEMO_MEMBER_SINCE,
    },
    {
        "id": "david",
        "displayName": "David Pham",
        "email": "david@example.com",
        "password": "Demo123",
        "memberSince": DEMO_MEMBER_SINCE,
    },
    {
        "id": "existing",
        "displayName": "Existing User",
        "email": "existing@example.com",
        "password": "Demo123",
        "memberSince": DEMO_MEMBER_SINCE,
    },
]


def ensure_seed_user(store, user):
    """Create a seed user if it does not already exist.

    Returns the created user, or ``None`` when the user already exists --
    nothing is overwritten (not the password or bank details).
    """
    email = user["email"].strip().lower()
    if store.find_by_email(email) is not None:
        return None
    return store.create_user(
        {
            "id": user["id"],
            "displayName": user["displayName"],
            "email": email,
            "passwordHash": generate_password_hash(user["password"]),
            "memberSince": user["memberSince"],
            "bankName": user.get("bankName"),
            "accountNumber": user.get("accountNumber"),
            "accountHolder": user.get("accountHolder"),
            "sessionVersion": 0,
        }
    )


def seed_users(store):
    """Seed all demo/test users into *store*, skipping any that already exist.

    Returns the list of emails that were created.
    """
    created = []
    for user in SEED_USERS:
        if ensure_seed_user(store, user) is not None:
            created.append(user["email"])
    return created


def seed_groups_and_memberships(db):
    """Seed demo groups and memberships, skipping anything that already exists.

    Relationships:

    * ``grp_dalat`` ("\u0110\u00e0 L\u1eadt trip 2026"): ``minh`` is the
      Organizer/creator (demo owner / group owner).
    * ``grp_phong3b`` ("Ph\u00f2ng 3B"): ``alice`` is the Organizer/creator;
      ``bob`` and ``charlie`` are Members.
    * ``david`` has no membership (nonmember).
    """
    groups = db["groups"]
    memberships = db["group_memberships"]
    invitations = db["group_invitations"]

    now = datetime.now(timezone.utc)

    groups_to_create = [
        {
            "id": "grp_dalat",
            "creator_id": "minh",
            "display_name": "\u0110\u00e0 L\u1eadt trip 2026",
            "description": "A long weekend, shared food and plenty of coffee.",
            "memberships": [("mem_dalat_minh", "minh", "Organizer")],
            "invitation": ("inv_dalat", "dalat2026"),
        },
        {
            "id": "grp_phong3b",
            "creator_id": "alice",
            "display_name": "Ph\u00f2ng 3B",
            "description": "Rent, internet and everyday things for the flat.",
            "memberships": [
                ("mem_phong3b_alice", "alice", "Organizer"),
                ("mem_phong3b_bob", "bob", "Member"),
                ("mem_phong3b_charlie", "charlie", "Member"),
            ],
            "invitation": ("inv_phong3b", "phong3b2026"),
        },
    ]

    for spec in groups_to_create:
        gid = spec["id"]

        # Never overwrite an existing group.
        if groups.find_one({"_id": gid}) is None:
            groups.insert_one(
                {
                    "_id": gid,
                    "creator_id": spec["creator_id"],
                    "display_name": spec["display_name"],
                    "description": spec["description"],
                    "max_member": 50,
                    "created_at": now,
                }
            )

        # Create each membership only if no active membership already exists
        # for this (group, user) pair. The collection's partial unique index
        # enforces this, but we check first so seeding stays idempotent and
        # never raises on repeated runs.
        for mid, uid, role in spec["memberships"]:
            if (
                memberships.find_one({"_id": mid}) is None
                and memberships.find_one(
                    {"group_id": gid, "user_id": uid, "status": "Active"}
                )
                is None
            ):
                memberships.insert_one(
                    {
                        "_id": mid,
                        "group_id": gid,
                        "user_id": uid,
                        "role": role,
                        "status": "Active",
                        "created_at": now,
                    }
                )

        # Create the invitation only if missing.
        iid, code = spec["invitation"]
        if invitations.find_one({"_id": iid}) is None and invitations.find_one(
            {"group_id": gid}
        ) is None:
            invitations.insert_one(
                {
                    "_id": iid,
                    "join_code": code,
                    "group_id": gid,
                    "duration": 7,
                    "created_at": now,
                }
            )


def _seed_database(db):
    """Seed demo/test users and relationships without overwriting existing data.

    Users are created through :func:`seed_users`, which delegates to
    :func:`ensure_seed_user` -- the same function used by
    ``backend.auth.seed_demo_user``. Existing accounts, passwords, and bank
    details are never overwritten.
    """
    from backend.store import MongoUserStore

    user_store = MongoUserStore(db=db)
    seed_users(user_store)
    seed_groups_and_memberships(db)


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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Initialize the SplitNest database.")
    parser.add_argument("--seed-demo", action="store_true", help="Add demo/test data to a local database.")
    args = parser.parse_args()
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
                    raise RuntimeError(
                        f"{cname}: {invalid} existing documents violate the target schema. "
                        "Review before initialization."
                    )

    for name, value in vars(collection).items():
        if name.endswith("_validator"):
            cname = name.removesuffix("_validator")
            create_collection(db, cname, value)

    ensure_all_indexes(db)
    db.expense_shares.create_index([("expense_id", 1), ("participant_id", 1)], unique=True)

    if args.seed_demo:
        _seed_database(db)
