from datetime import datetime, timezone
from typing import Any

import pymongo
import pytest

from backend.store import (
    DuplicateMembershipError,
    MemoryGroupStore,
    MemoryUserStore,
    MongoGroupStore,
    MongoUserStore,
)


class FakeCollection:
    def __init__(self) -> None:
        self.documents: dict[str, dict[str, Any]] = {}
        self.indexes: list[tuple[str, bool]] = []

    def create_index(self, field: str, unique: bool = False) -> None:
        self.indexes.append((field, unique))

    def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        key = query.get("_id")
        if key is not None:
            document = self.documents.get(key)
            return dict(document) if document else None

        email = query.get("email")
        return next(
            (
                dict(document)
                for document in self.documents.values()
                if document["email"] == email
            ),
            None,
        )

    def find(self, query: dict[str, Any]) -> list[dict[str, Any]]:
        id_criteria = query.get("_id")
        if isinstance(id_criteria, dict) and "$in" in id_criteria:
            wanted = set(id_criteria["$in"])
            return [
                dict(document)
                for document in self.documents.values()
                if document.get("_id") in wanted
            ]
        return [
            dict(document)
            for document in self.documents.values()
            if all(document.get(field) == value for field, value in query.items())
        ]

    def insert_one(self, document: dict[str, Any]) -> None:
        if any(existing["email"] == document["email"] for existing in self.documents.values()):
            raise pymongo.errors.DuplicateKeyError("duplicate email")
        self.documents[document["_id"]] = dict(document)

    def update_one(self, query: dict[str, Any], update: dict[str, Any]) -> None:
        document = self.documents.get(query["_id"])
        if document:
            document.update(update.get("$set", {}))
            for field in update.get("$unset", {}):
                document.pop(field, None)


class FakeDatabase:
    def __init__(self, collection: FakeCollection) -> None:
        self.collection = collection

    def __getitem__(self, name: str) -> FakeCollection:
        assert name == "users"
        return self.collection


class FakeAdmin:
    def __init__(self) -> None:
        self.commands: list[str] = []

    def command(self, name: str) -> dict[str, int]:
        self.commands.append(name)
        return {"ok": 1}


class FakeMongoClient:
    def __init__(self, collection: FakeCollection) -> None:
        self.admin = FakeAdmin()
        self.database = FakeDatabase(collection)

    def __getitem__(self, name: str) -> FakeDatabase:
        assert name == "splitnest"
        return self.database

    def close(self) -> None:
        pass


class FakeGroupCollection:
    def __init__(self, indexes: dict[str, dict[str, Any]] | None = None) -> None:
        self.documents: dict[str, dict[str, Any]] = {}
        self.indexes = indexes or {"_id_": {"key": [("_id", 1)]}}

    def index_information(self) -> dict[str, dict[str, Any]]:
        return {name: dict(spec) for name, spec in self.indexes.items()}

    def create_index(
        self, keys: Any, name: str | None = None, **options: Any
    ) -> str:
        normalized_keys = keys if isinstance(keys, list) else [(keys, 1)]
        index_name = name or "_".join(
            f"{field}_{direction}" for field, direction in normalized_keys
        )
        existing = self.indexes.get(index_name)
        if existing is not None:
            if existing.get("key") != normalized_keys or any(
                existing.get(option) != value for option, value in options.items()
            ):
                raise pymongo.errors.OperationFailure(
                    f"Index with name: {index_name} already exists with different options",
                    code=85,
                )
            return index_name

        self.indexes[index_name] = {"key": normalized_keys, **options}
        return index_name

    def drop_index(self, name: str) -> None:
        if name not in self.indexes:
            raise pymongo.errors.OperationFailure("index not found", code=27)
        del self.indexes[name]

    def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        return next(
            (
                dict(document)
                for document in self.documents.values()
                if all(document.get(field) == value for field, value in query.items())
            ),
            None,
        )

    def find(self, query: dict[str, Any]) -> list[dict[str, Any]]:
        return [
            dict(document)
            for document in self.documents.values()
            if all(document.get(field) == value for field, value in query.items())
        ]

    def insert_one(self, document: dict[str, Any]) -> None:
        self._check_unique(document)
        self.documents[document["_id"]] = dict(document)

    def _check_unique(self, document: dict[str, Any]) -> None:
        for spec in self.indexes.values():
            if not spec.get("unique"):
                continue
            fields = [field for field, _ in spec.get("key", [])]
            partial = spec.get("partialFilterExpression")
            if partial and not all(
                document.get(field) == value for field, value in partial.items()
            ):
                continue
            if any(
                all(existing.get(field) == document.get(field) for field in fields)
                for existing in self.documents.values()
            ):
                raise pymongo.errors.DuplicateKeyError("duplicate key")


class FakeGroupDatabase:
    def __init__(self, collections: dict[str, FakeGroupCollection]) -> None:
        self.collections = collections

    def __getitem__(self, name: str) -> FakeGroupCollection:
        return self.collections[name]


class FakeGroupMongoClient:
    def __init__(self, database: FakeGroupDatabase) -> None:
        self.admin = FakeAdmin()
        self.database = database

    def __getitem__(self, name: str) -> FakeGroupDatabase:
        assert name == "splitnest"
        return self.database

    def close(self) -> None:
        pass


def make_group_client(
    memberships: FakeGroupCollection | None = None,
) -> tuple[FakeGroupMongoClient, dict[str, FakeGroupCollection]]:
    collections = {
        "groups": FakeGroupCollection(),
        "group_memberships": memberships or FakeGroupCollection(),
        "group_invitations": FakeGroupCollection(),
    }
    return FakeGroupMongoClient(FakeGroupDatabase(collections)), collections


def test_mongo_user_store_persists_users_and_normalizes_email(
    monkeypatch,
) -> None:
    collection = FakeCollection()
    client = FakeMongoClient(collection)
    monkeypatch.setattr(pymongo, "MongoClient", lambda *args, **kwargs: client)

    first_store = MongoUserStore("mongodb://localhost", "splitnest")
    user = {
        "id": "usr_123",
        "displayName": "Minh",
        "email": "Minh@Example.com",
        "passwordHash": "secure-hash",
        "memberSince": "2026-11-21",
        "bankName": "Vietcombank",
        "accountNumber": "0123456789",
        "accountHolder": "LE QUANG MINH",
        "sessionVersion": 0,
    }
    first_store.create_user(user)

    stored = collection.documents["usr_123"]
    restarted_store = MongoUserStore("mongodb://localhost", "splitnest")
    loaded = restarted_store.find_by_email("MINH@example.com")

    assert stored["display_name"] == "Minh"
    assert stored["hashed_password"] == "secure-hash"
    assert stored["created_at"].tzinfo == timezone.utc
    assert stored["bank_name"] == "Vietcombank"
    assert stored["account_number"] == "0123456789"
    assert stored["account_holder"] == "LE QUANG MINH"
    assert "displayName" not in stored
    assert "sessionVersion" not in stored
    assert "session_version" not in stored
    assert "bank_details" not in stored
    assert "bankDetails" not in stored
    assert loaded is not None
    assert loaded["id"] == "usr_123"
    assert loaded["displayName"] == "Minh"
    assert loaded["email"] == "minh@example.com"
    assert loaded["passwordHash"] == "secure-hash"
    assert loaded["bankName"] == "Vietcombank"
    assert loaded["accountNumber"] == "0123456789"
    assert loaded["accountHolder"] == "LE QUANG MINH"
    assert "bankDetails" not in loaded
    assert "bank_details" not in loaded
    assert client.admin.commands == ["ping", "ping"]
    assert collection.indexes == []


def test_memory_user_store_find_by_ids_returns_matching_users() -> None:
    store = MemoryUserStore()
    store.create_user(
        {"id": "usr_1", "displayName": "One", "email": "one@example.com", "passwordHash": "x", "memberSince": "2026-01-01"}
    )
    store.create_user(
        {"id": "usr_2", "displayName": "Two", "email": "two@example.com", "passwordHash": "x", "memberSince": "2026-01-01"}
    )
    store.create_user(
        {"id": "usr_3", "displayName": "Three", "email": "three@example.com", "passwordHash": "x", "memberSince": "2026-01-01"}
    )

    found = store.find_by_ids(["usr_2", "usr_1", "usr_2", "usr_missing"])

    assert {user["id"] for user in found} == {"usr_1", "usr_2"}
    assert {user["id"]: user["displayName"] for user in found} == {"usr_1": "One", "usr_2": "Two"}


def test_mongo_user_store_find_by_ids_uses_single_in_query(monkeypatch) -> None:
    collection = FakeCollection()
    collection.documents.update(
        {
            "usr_1": {
                "_id": "usr_1",
                "display_name": "One",
                "email": "one@example.com",
                "hashed_password": "x",
                "created_at": datetime(2026, 1, 1, tzinfo=timezone.utc),
            },
            "usr_2": {
                "_id": "usr_2",
                "display_name": "Two",
                "email": "two@example.com",
                "hashed_password": "x",
                "created_at": datetime(2026, 1, 1, tzinfo=timezone.utc),
            },
        }
    )
    client = FakeMongoClient(collection)
    monkeypatch.setattr(pymongo, "MongoClient", lambda *args, **kwargs: client)
    store = MongoUserStore("mongodb://localhost", "splitnest")

    captured: dict[str, Any] = {}

    def find(query, *args, **kwargs):
        captured["query"] = query
        ids = query.get("_id", {}).get("$in", [])
        return [dict(collection.documents[id_]) for id_ in ids if id_ in collection.documents]

    monkeypatch.setattr(collection, "find", find)

    found = store.find_by_ids(["usr_2", "usr_1", "usr_missing"])

    assert captured["query"] == {"_id": {"$in": ["usr_2", "usr_1", "usr_missing"]}}
    assert {user["id"]: user["displayName"] for user in found} == {"usr_1": "One", "usr_2": "Two"}


def test_mongo_group_store_finds_rejoined_active_membership(monkeypatch) -> None:
    memberships = FakeGroupCollection()
    memberships.documents.update(
        {
            "mem_old": {
                "_id": "mem_old",
                "group_id": "grp_1",
                "user_id": "usr_1",
                "role": "Member",
                "status": "Left",
                "created_at": "2026-11-20T10:00:00+00:00",
            },
            "mem_new": {
                "_id": "mem_new",
                "group_id": "grp_1",
                "user_id": "usr_1",
                "role": "Member",
                "status": "Active",
                "created_at": "2026-11-24T10:00:00+00:00",
            },
        }
    )
    client, _ = make_group_client(memberships)
    monkeypatch.setattr(pymongo, "MongoClient", lambda *args, **kwargs: client)

    store = MongoGroupStore("mongodb://localhost", "splitnest")
    active_membership = store.find_membership("grp_1", "usr_1")

    assert active_membership is not None
    assert active_membership["id"] == "mem_new"
    assert active_membership["status"] == "Active"
    assert "mem_old" in memberships.documents


def test_mongo_store_maps_profile_updates_without_persisting_session_version(
    monkeypatch,
) -> None:
    collection = FakeCollection()

    class FakeClientConstructor(FakeMongoClient):
        def __init__(self, *args, **kwargs) -> None:
            super().__init__(collection)

    monkeypatch.setattr(pymongo, "MongoClient", FakeClientConstructor)
    store = MongoUserStore("mongodb://localhost", "splitnest")
    store.create_user(
        {
            "id": "usr_profile",
            "displayName": "Minh",
            "email": "minh@example.com",
            "passwordHash": "secure-hash",
            "memberSince": "2026-11-21",
            "bankName": None,
            "accountNumber": None,
            "accountHolder": None,
            "sessionVersion": 0,
        }
    )

    updated = store.update_user(
        "usr_profile",
        {
            "bankName": "Vietcombank",
            "accountNumber": "12345678",
            "accountHolder": "MINH LE",
            "sessionVersion": 1,
        },
    )

    assert updated is not None
    assert updated["bankName"] == "Vietcombank"
    assert updated["accountNumber"] == "12345678"
    assert updated["accountHolder"] == "MINH LE"
    assert "bankDetails" not in updated
    assert "bank_details" not in updated
    assert "sessionVersion" not in collection.documents["usr_profile"]
    assert "session_version" not in collection.documents["usr_profile"]
    assert "bank_details" not in collection.documents["usr_profile"]
    assert "bankDetails" not in collection.documents["usr_profile"]
    assert collection.documents["usr_profile"]["bank_name"] == "Vietcombank"
    assert collection.documents["usr_profile"]["account_number"] == "12345678"
    assert collection.documents["usr_profile"]["account_holder"] == "MINH LE"

    partial = store.update_user("usr_profile", {"bankName": "MB Bank"})
    assert partial is not None
    assert partial["bankName"] == "MB Bank"
    assert partial["accountNumber"] == "12345678"
    assert partial["accountHolder"] == "MINH LE"
    assert collection.documents["usr_profile"]["bank_name"] == "MB Bank"

    cleared = store.update_user(
        "usr_profile",
        {"bankName": None, "accountNumber": None, "accountHolder": None},
    )
    assert cleared is not None
    assert cleared["bankName"] is None
    assert cleared["accountNumber"] is None
    assert cleared["accountHolder"] is None
    assert "bank_name" not in collection.documents["usr_profile"]
    assert "account_number" not in collection.documents["usr_profile"]
    assert "account_holder" not in collection.documents["usr_profile"]
    assert "bank_details" not in collection.documents["usr_profile"]


def test_mongo_group_store_finds_invitation_by_join_code(monkeypatch) -> None:
    client, collections = make_group_client()
    collections["group_invitations"].documents["inv_1"] = {
        "join_code": "abc123",
        "group_id": "grp_1",
        "duration": 7,
        "created_at": datetime(2026, 11, 24, tzinfo=timezone.utc),
    }
    monkeypatch.setattr(pymongo, "MongoClient", lambda *args, **kwargs: client)
    store = MongoGroupStore("mongodb://localhost", "splitnest")

    invitation = store.find_invitation_by_join_code("abc123")

    assert invitation is not None
    assert invitation["joinCode"] == "abc123"
    assert invitation["groupId"] == "grp_1"
    assert invitation["durationDays"] == 7
    assert store.find_invitation_by_join_code("missing") is None


def test_mongo_group_store_lists_active_memberships_in_order(monkeypatch) -> None:
    memberships = FakeGroupCollection()
    memberships.documents.update(
        {
            "mem_late": {
                "_id": "mem_late",
                "group_id": "grp_1",
                "user_id": "usr_late",
                "role": "Member",
                "status": "Active",
                "created_at": datetime(2026, 11, 2, tzinfo=timezone.utc),
            },
            "mem_organizer": {
                "_id": "mem_organizer",
                "group_id": "grp_1",
                "user_id": "usr_organizer",
                "role": "Organizer",
                "status": "Active",
                "created_at": datetime(2026, 12, 1, tzinfo=timezone.utc),
            },
            "mem_early": {
                "_id": "mem_early",
                "group_id": "grp_1",
                "user_id": "usr_early",
                "role": "Member",
                "status": "Active",
                "created_at": datetime(2026, 11, 1, tzinfo=timezone.utc),
            },
            "mem_left": {
                "_id": "mem_left",
                "group_id": "grp_1",
                "user_id": "usr_left",
                "role": "Member",
                "status": "Left",
                "created_at": datetime(2026, 10, 1, tzinfo=timezone.utc),
            },
        }
    )
    client, _ = make_group_client(memberships)
    monkeypatch.setattr(pymongo, "MongoClient", lambda *args, **kwargs: client)
    store = MongoGroupStore("mongodb://localhost", "splitnest")

    active = store.list_active_memberships("grp_1")

    assert [membership["id"] for membership in active] == [
        "mem_organizer",
        "mem_early",
        "mem_late",
    ]


def test_mongo_group_store_rejects_duplicate_active_membership(
    monkeypatch,
) -> None:
    client, collections = make_group_client()
    # The store no longer creates indexes; the active-membership uniqueness
    # index is managed centrally (database/indexes.py) and must exist for the
    # duplicate-key path below to behave as it does in a initialized database.
    collections["group_memberships"].create_index(
        [("group_id", 1), ("user_id", 1)],
        name="uniq_active_membership",
        unique=True,
        partialFilterExpression={"status": "Active"},
    )
    monkeypatch.setattr(pymongo, "MongoClient", lambda *args, **kwargs: client)
    store = MongoGroupStore("mongodb://localhost", "splitnest")

    store.create_membership(
        {
            "id": "mem_1",
            "groupId": "grp_1",
            "userId": "usr_1",
            "role": "Member",
            "status": "Active",
            "createdAt": "2026-11-24T10:00:00+00:00",
        }
    )

    with pytest.raises(DuplicateMembershipError):
        store.create_membership(
            {
                "id": "mem_2",
                "groupId": "grp_1",
                "userId": "usr_1",
                "role": "Member",
                "status": "Active",
                "createdAt": "2026-11-25T10:00:00+00:00",
            }
        )

    store.create_membership(
        {
            "id": "mem_3",
            "groupId": "grp_1",
            "userId": "usr_1",
            "role": "Member",
            "status": "Left",
            "createdAt": "2026-11-26T10:00:00+00:00",
        }
    )


def test_memory_group_store_invitation_and_active_membership_helpers() -> None:
    store = MemoryGroupStore()
    store.create_group(
        {
            "id": "grp_1",
            "name": "Trip",
            "description": "",
            "creatorId": "usr_owner",
            "maxMember": 50,
            "createdAt": "2026-11-24T10:00:00+00:00",
        },
        {
            "id": "mem_owner",
            "groupId": "grp_1",
            "userId": "usr_owner",
            "role": "Organizer",
            "status": "Active",
            "createdAt": "2026-11-24T10:00:00+00:00",
        },
        {
            "joinCode": "abc123",
            "groupId": "grp_1",
            "durationDays": 7,
            "createdAt": "2026-11-24T10:00:00+00:00",
        },
    )
    store.create_membership(
        {
            "id": "mem_old",
            "groupId": "grp_1",
            "userId": "usr_1",
            "role": "Member",
            "status": "Left",
            "createdAt": "2026-11-20T10:00:00+00:00",
        }
    )
    store.create_membership(
        {
            "id": "mem_new",
            "groupId": "grp_1",
            "userId": "usr_1",
            "role": "Member",
            "status": "Active",
            "createdAt": "2026-11-25T10:00:00+00:00",
        }
    )

    invitation = store.find_invitation_by_join_code("abc123")
    assert invitation is not None
    assert invitation["groupId"] == "grp_1"
    assert store.find_invitation_by_join_code("missing") is None

    assert [item["id"] for item in store.list_active_memberships("grp_1")] == [
        "mem_owner",
        "mem_new",
    ]
    active = store.find_membership("grp_1", "usr_1")
    assert active is not None
    assert active["id"] == "mem_new"

    with pytest.raises(DuplicateMembershipError):
        store.create_membership(
            {
                "id": "mem_duplicate",
                "groupId": "grp_1",
                "userId": "usr_1",
                "role": "Member",
                "status": "Active",
                "createdAt": "2026-11-26T10:00:00+00:00",
            }
        )


def test_memory_group_store_find_group_returns_all_active_member_ids() -> None:
    store = MemoryGroupStore()
    now = "2026-11-24T10:00:00+00:00"
    store.create_group(
        {
            "id": "grp_1",
            "name": "Trip",
            "description": "",
            "creatorId": "usr_owner",
            "maxMember": 50,
            "createdAt": now,
        },
        {
            "id": "mem_owner",
            "groupId": "grp_1",
            "userId": "usr_owner",
            "role": "Organizer",
            "status": "Active",
            "createdAt": now,
        },
        {
            "id": "inv_1",
            "joinCode": "abc123",
            "groupId": "grp_1",
            "durationDays": 7,
            "createdAt": now,
        },
    )
    store.create_membership(
        {
            "id": "mem_a",
            "groupId": "grp_1",
            "userId": "usr_a",
            "role": "Member",
            "status": "Active",
            "createdAt": now,
        }
    )
    store.create_membership(
        {
            "id": "mem_left",
            "groupId": "grp_1",
            "userId": "usr_left",
            "role": "Member",
            "status": "Left",
            "createdAt": now,
        }
    )

    group = store.find_group("grp_1")

    # The organizer is a member; active members are included; left/inactive
    # members are excluded.
    assert group["memberIds"] == ["usr_owner", "usr_a"]


def test_mongo_group_store_find_group_returns_all_active_member_ids(monkeypatch) -> None:
    memberships = FakeGroupCollection()
    memberships.documents.update(
        {
            "mem_owner": {
                "_id": "mem_owner",
                "group_id": "grp_1",
                "user_id": "usr_owner",
                "role": "Organizer",
                "status": "Active",
                "created_at": datetime(2026, 11, 24, tzinfo=timezone.utc),
            },
            "mem_a": {
                "_id": "mem_a",
                "group_id": "grp_1",
                "user_id": "usr_a",
                "role": "Member",
                "status": "Active",
                "created_at": datetime(2026, 11, 24, tzinfo=timezone.utc),
            },
            "mem_left": {
                "_id": "mem_left",
                "group_id": "grp_1",
                "user_id": "usr_left",
                "role": "Member",
                "status": "Left",
                "created_at": datetime(2026, 11, 20, tzinfo=timezone.utc),
            },
        }
    )
    groups = FakeGroupCollection()
    groups.documents.update(
        {
            "grp_1": {
                "_id": "grp_1",
                "creator_id": "usr_owner",
                "display_name": "Trip",
                "description": "",
                "max_member": 50,
                "created_at": datetime(2026, 11, 24, tzinfo=timezone.utc),
            }
        }
    )
    collections = {
        "groups": groups,
        "group_memberships": memberships,
        "group_invitations": FakeGroupCollection(),
    }
    client = FakeGroupMongoClient(FakeGroupDatabase(collections))
    monkeypatch.setattr(pymongo, "MongoClient", lambda *args, **kwargs: client)
    store = MongoGroupStore("mongodb://localhost", "splitnest")

    group = store.find_group("grp_1")

    assert group["memberIds"] == ["usr_owner", "usr_a"]
