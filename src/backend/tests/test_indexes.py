"""Tests for the centralized MongoDB index management in ``database/indexes.py``."""

from unittest.mock import MagicMock

import pytest
from pymongo.errors import OperationFailure

from database.indexes import (
    ensure_all_indexes,
    ensure_index,
    ensure_repayment_report_indexes,
)


class FakeCollection:
    """A small stand-in for a pymongo collection focused on index management."""

    def __init__(self, indexes=None) -> None:
        self.indexes = dict(indexes or {"_id_": {"key": [("_id", 1)]}})
        self.created: list[str] = []
        self.dropped: list[str] = []
        self.create_index_calls: int = 0

    def index_information(self):
        return {name: dict(spec) for name, spec in self.indexes.items()}

    def create_index(self, keys, name=None, **options):
        self.create_index_calls += 1
        normalized = keys if isinstance(keys, list) else [(keys, 1)]
        index_name = name or "_".join(
            f"{field}_{direction}" for field, direction in normalized
        )
        key = [tuple(entry) for entry in normalized]
        if index_name in self.indexes:
            existing = self.indexes[index_name]
            if (
                existing.get("key") != key
                or any(
                    existing.get(option) != value
                    for option, value in options.items()
                )
            ):
                raise OperationFailure("IndexOptionsConflict", code=85)
            return index_name
        self.indexes[index_name] = {"key": key, **options}
        self.created.append(index_name)
        return index_name

    def drop_index(self, name) -> None:
        if name not in self.indexes:
            raise OperationFailure("index not found", code=27)
        del self.indexes[name]
        self.dropped.append(name)

    def aggregate(self, pipeline):
        return _PendingCursor([])


class FakeDatabase:
    def __init__(self, collections) -> None:
        self.collections = collections

    def __getattr__(self, name):
        if name in self.collections:
            return self.collections[name]
        raise AttributeError(name)

    def __getitem__(self, name):
        return self.collections[name]


def test_ensure_index_creates_named_index() -> None:
    collection = FakeCollection()
    ensure_index(collection, "email", name="email_unique", unique=True)

    assert collection.indexes["email_unique"] == {
        "key": [("email", 1)],
        "unique": True,
    }


def test_ensure_index_is_idempotent_and_does_not_recreate() -> None:
    collection = FakeCollection()
    ensure_index(collection, "email", name="email_unique", unique=True)
    ensure_index(collection, "email", name="email_unique", unique=True)

    assert collection.create_index_calls == 1
    assert collection.indexes["email_unique"]["unique"] is True


def test_ensure_index_replaces_legacy_same_key_different_name() -> None:
    # A legacy index with the same keys and options under a different name
    # (for example ``email_1``) must be consolidated under the canonical name
    # instead of being left to conflict with it.
    collection = FakeCollection(
        {"_id_": {"key": [("_id", 1)]}, "email_1": {"key": [("email", 1)], "unique": True}}
    )
    ensure_index(collection, "email", name="email_unique", unique=True)

    assert "email_1" not in collection.indexes
    assert collection.indexes["email_unique"] == {"key": [("email", 1)], "unique": True}
    assert collection.dropped == ["email_1"]


def test_ensure_index_replaces_same_name_different_definition() -> None:
    collection = FakeCollection(
        {"_id_": {"key": [("_id", 1)]}, "email_unique": {"key": [("email", 1)]}}
    )
    ensure_index(collection, "email", name="email_unique", unique=True)

    assert collection.indexes["email_unique"] == {"key": [("email", 1)], "unique": True}
    assert collection.dropped == ["email_unique"]


def test_ensure_index_keeps_legacy_index_with_different_options() -> None:
    # Same keys but different options are allowed to coexist; the legacy index
    # is not blindly dropped just because the keys match.
    collection = FakeCollection(
        {"_id_": {"key": [("_id", 1)]}, "email_1": {"key": [("email", 1)]}}
    )
    ensure_index(collection, "email", name="email_unique", unique=True)

    assert "email_1" in collection.indexes
    assert collection.indexes["email_unique"] == {"key": [("email", 1)], "unique": True}


def test_ensure_index_propagates_non_conflict_errors() -> None:
    collection = FakeCollection()

    def failing_create_index(keys, name=None, **options):
        raise OperationFailure("server error", code=11000)

    collection.create_index = failing_create_index  # type: ignore[method-assign]
    with pytest.raises(OperationFailure, match="server error"):
        ensure_index(collection, "email", name="email_unique", unique=True)


def test_ensure_index_recovers_from_concurrent_creation_conflict() -> None:
    # Simulates another process creating the same-named index concurrently:
    # the first create raises code 85, the retry succeeds.
    collection = FakeCollection()
    attempts = 0

    def flaky_create_index(keys, name=None, **options):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OperationFailure("Index already exists", code=85)
        normalized = keys if isinstance(keys, list) else [(keys, 1)]
        index_name = name or "_".join(
            f"{field}_{direction}" for field, direction in normalized
        )
        collection.indexes[index_name] = {
            "key": [tuple(entry) for entry in normalized],
            **options,
        }
        return index_name

    collection.create_index = flaky_create_index  # type: ignore[method-assign]
    # drop_index on a not-yet-created name raises code 27 and is ignored.
    ensure_index(collection, "email", name="email_unique", unique=True)

    assert attempts == 2
    assert collection.indexes["email_unique"] == {"key": [("email", 1)], "unique": True}


def test_ensure_repayment_report_indexes_replaces_legacy_unique_chronological() -> None:
    reports = FakeCollection(
        {
            "_id_": {"key": [("_id", 1)]},
            "legacy_chronological": {
                "key": [("expense_id", 1), ("debtor_id", 1), ("created_at", 1)],
                "unique": True,
            },
        }
    )
    ensure_repayment_report_indexes(reports)

    assert "legacy_chronological" not in reports.indexes
    assert reports.indexes["reports_chronological"] == {
        "key": [("expense_id", 1), ("debtor_id", 1), ("created_at", 1)],
    }
    assert reports.indexes["reports_debtor_created_at"] == {
        "key": [("debtor_id", 1), ("created_at", -1)],
    }
    assert reports.indexes["uniq_pending_repayment_report"] == {
        "key": [("expense_id", 1), ("debtor_id", 1)],
        "unique": True,
        "partialFilterExpression": {"status": "Pending"},
    }


def test_ensure_repayment_report_indexes_is_idempotent() -> None:
    reports = FakeCollection()
    ensure_repayment_report_indexes(reports)
    calls_before = reports.create_index_calls
    ensure_repayment_report_indexes(reports)

    assert reports.create_index_calls == calls_before


class _PendingCursor:
    def __init__(self, rows) -> None:
        self.rows = rows

    def __enter__(self):
        return iter(self.rows)

    def __exit__(self, *args) -> None:
        return None


def test_ensure_repayment_report_indexes_rejects_duplicate_pending_reports() -> None:
    reports = MagicMock()
    reports.index_information.return_value = {}
    reports.aggregate.return_value = _PendingCursor([
        {"_id": {"expense_id": "exp_1", "debtor_id": "usr_1"}, "count": 2}
    ])

    with pytest.raises(RuntimeError, match="duplicate pending"):
        ensure_repayment_report_indexes(reports)


def test_ensure_all_indexes_creates_every_canonical_index() -> None:
    collections = {name: FakeCollection() for name in (
        "users", "groups", "group_invitations", "group_memberships",
        "expenses", "repayment_obligations", "repayment_reports",
    )}
    db = FakeDatabase(collections)

    ensure_all_indexes(db)

    assert collections["users"].indexes["email_unique"]["unique"] is True
    assert collections["groups"].indexes["groups_creator_id"] == {
        "key": [("creator_id", 1)]
    }
    assert collections["group_invitations"].indexes["invitations_join_code"]["unique"] is True
    assert collections["group_invitations"].indexes["invitations_group_id"]["unique"] is True
    assert collections["group_memberships"].indexes["uniq_active_membership"] == {
        "key": [("group_id", 1), ("user_id", 1)],
        "unique": True,
        "partialFilterExpression": {"status": "Active"},
    }
    assert collections["group_memberships"].indexes["memberships_user_id"] == {
        "key": [("user_id", 1)]
    }
    assert collections["expenses"].indexes["expenses_group_id_created_at"] == {
        "key": [("group_id", 1), ("created_at", 1)]
    }
    assert collections["expenses"].indexes["expenses_creator_id"] == {"key": [("creator_id", 1)]}
    assert collections["repayment_obligations"].indexes["obligations_expense_debtor_unique"] == {
        "key": [("expense_id", 1), ("debtor_id", 1)],
        "unique": True,
    }
    assert collections["repayment_obligations"].indexes["obligations_debtor_status"] == {
        "key": [("debtor_id", 1), ("status", 1)]
    }
    assert "uniq_pending_repayment_report" in collections["repayment_reports"].indexes


def test_ensure_all_indexes_is_idempotent() -> None:
    collections = {name: FakeCollection() for name in (
        "users", "groups", "group_invitations", "group_memberships",
        "expenses", "repayment_obligations", "repayment_reports",
    )}
    db = FakeDatabase(collections)
    ensure_all_indexes(db)
    calls_before = sum(c.create_index_calls for c in collections.values())

    ensure_all_indexes(db)

    assert sum(c.create_index_calls for c in collections.values()) == calls_before
