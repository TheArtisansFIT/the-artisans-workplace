"""Centralized MongoDB index management for SplitNest.

All index definitions live in this module as the single source of truth.
Initialization is idempotent and safe to repeat:

* An index that already exists with its canonical name, keys, and options is
  left untouched (nothing is dropped or recreated on repeat runs).
* A legacy index with the same keys and options under a different name is
  consolidated under the canonical name instead of being left to conflict
  with it.
* Indexes are never blindly dropped or recreated on every startup.

Index creation that used to live in ``database/initialize.py`` and in the
MongoDB store constructors (``backend/store.py``) now happens here. It is
driven by the one-time initialization script ``database/initialize.py``,
not by every application boot.
"""

from __future__ import annotations

from pymongo.errors import OperationFailure

# Canonical index names. Use these consistently everywhere indexes are
# referenced so there is never more than one name for the same index.
USERS_EMAIL_INDEX = "email_unique"
GROUPS_CREATOR_INDEX = "groups_creator_id"
INVITATIONS_JOIN_CODE_INDEX = "invitations_join_code"
INVITATIONS_GROUP_ID_INDEX = "invitations_group_id"
MEMBERSHIPS_ACTIVE_INDEX = "uniq_active_membership"
MEMBERSHIPS_USER_INDEX = "memberships_user_id"
EXPENSES_GROUP_CREATED_INDEX = "expenses_group_id_created_at"
EXPENSES_CREATOR_INDEX = "expenses_creator_id"
OBLIGATIONS_EXPENSE_DEBTOR_INDEX = "obligations_expense_debtor_unique"
OBLIGATIONS_DEBTOR_STATUS_INDEX = "obligations_debtor_status"
REPORTS_CHRONOLOGICAL_INDEX = "reports_chronological"
REPORTS_DEBTOR_CREATED_INDEX = "reports_debtor_created_at"
REPORTS_PENDING_UNIQUE_INDEX = "uniq_pending_repayment_report"


def _normalize_keys(keys):
    """Normalize index keys to a list of ``(field, direction)`` tuples."""
    if not isinstance(keys, list):
        keys = [(keys, 1)]
    normalized = []
    for item in keys:
        field, direction = item[0], item[1]
        if direction in ("asc", 1):
            direction = 1
        elif direction in ("desc", -1):
            direction = -1
        normalized.append((field, direction))
    return normalized


def _index_definition_matches(spec, wanted_keys, options):
    """Return True when an existing index spec equals the wanted definition."""
    existing_key = spec.get("key")
    if existing_key is None:
        return False
    existing_keys = [tuple(entry) for entry in existing_key]
    if existing_keys != wanted_keys:
        return False
    for option, value in options.items():
        if spec.get(option) != value:
            return False
    return True


def ensure_index(collection, keys, *, name, **options):
    """Idempotently ensure an index with the canonical name and definition.

    If an index with ``name`` already exists with the same keys and options,
    nothing is done. If it exists with a different definition, it is dropped
    and recreated. If a legacy index with the same keys and options exists
    under a different name, it is dropped first so the canonical index can be
    created without raising ``IndexOptionsConflict`` (code 85). Concurrent
    creation races (codes 85 and 86) are retried once.
    """
    wanted_keys = _normalize_keys(keys)
    existing = collection.index_information()

    if name in existing:
        spec = existing[name]
        if _index_definition_matches(spec, wanted_keys, options):
            return
        collection.drop_index(name)
    else:
        for existing_name, spec in existing.items():
            if existing_name == "_id_" or existing_name == name:
                continue
            if _index_definition_matches(spec, wanted_keys, options):
                collection.drop_index(existing_name)
                break

    try:
        collection.create_index(keys, name=name, **options)
    except OperationFailure as exc:
        if getattr(exc, "code", None) not in {85, 86}:
            raise
        try:
            collection.drop_index(name)
        except OperationFailure:
            pass
        collection.create_index(keys, name=name, **options)


def ensure_repayment_report_indexes(reports):
    """Ensure the repayment report indexes.

    Replaces the legacy unique chronological index on
    ``(expense_id, debtor_id, created_at)`` with the non-unique canonical
    index, and enforces at most one pending report per obligation through the
    partial unique index ``uniq_pending_repayment_report``.

    Duplicate pending reports must be resolved before calling this function;
    creating the partial unique index while they exist would fail.
    """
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

    # Replace the legacy unique chronological index with a non-unique one. The
    # legacy index may exist under any name, so match by key + uniqueness.
    for name, spec in list(reports.index_information().items()):
        if name == "_id_":
            continue
        existing_keys = [tuple(entry) for entry in spec.get("key", [])]
        if existing_keys == _normalize_keys(chronological) and spec.get("unique"):
            reports.drop_index(name)

    ensure_index(reports, chronological, name=REPORTS_CHRONOLOGICAL_INDEX)
    ensure_index(
        reports,
        [("debtor_id", 1), ("created_at", -1)],
        name=REPORTS_DEBTOR_CREATED_INDEX,
    )
    ensure_index(
        reports,
        [("expense_id", 1), ("debtor_id", 1)],
        name=REPORTS_PENDING_UNIQUE_INDEX,
        unique=True,
        partialFilterExpression={"status": "Pending"},
    )


def ensure_all_indexes(db):
    """Create or verify every canonical index for the SplitNest database."""
    ensure_index(
        db.users, "email", name=USERS_EMAIL_INDEX, unique=True
    )

    ensure_index(db.groups, "creator_id", name=GROUPS_CREATOR_INDEX)

    ensure_index(
        db.group_invitations, "join_code", name=INVITATIONS_JOIN_CODE_INDEX, unique=True
    )
    ensure_index(
        db.group_invitations, "group_id", name=INVITATIONS_GROUP_ID_INDEX, unique=True
    )

    ensure_index(
        db.group_memberships,
        [("group_id", 1), ("user_id", 1)],
        name=MEMBERSHIPS_ACTIVE_INDEX,
        unique=True,
        partialFilterExpression={"status": "Active"},
    )
    ensure_index(db.group_memberships, "user_id", name=MEMBERSHIPS_USER_INDEX)

    ensure_index(
        db.expenses,
        [("group_id", 1), ("created_at", 1)],
        name=EXPENSES_GROUP_CREATED_INDEX,
    )
    ensure_index(db.expenses, "creator_id", name=EXPENSES_CREATOR_INDEX)

    ensure_index(
        db.repayment_obligations,
        [("expense_id", 1), ("debtor_id", 1)],
        name=OBLIGATIONS_EXPENSE_DEBTOR_INDEX,
        unique=True,
    )
    ensure_index(
        db.repayment_obligations,
        [("debtor_id", 1), ("status", 1)],
        name=OBLIGATIONS_DEBTOR_STATUS_INDEX,
    )

    ensure_repayment_report_indexes(db.repayment_reports)
