"""User persistence for the SplitNest API."""

from __future__ import annotations

import logging
import threading
from datetime import date, datetime, time, timezone
from typing import Any, Protocol
from bson import BSON
from bson.int64 import Int64

from flask import Flask

logger = logging.getLogger(__name__)


class DuplicateEmailError(Exception):
    """Raised when a registration uses an email address that already exists."""


class DuplicateMembershipError(Exception):
    """Raised when a user already has an active membership in a group."""


class UserStore(Protocol):
    def find_by_email(self, email: str) -> dict[str, Any] | None: ...

    def find_by_id(self, user_id: str) -> dict[str, Any] | None: ...

    def create_user(self, user: dict[str, Any]) -> dict[str, Any]: ...

    def update_user(self, user_id: str, changes: dict[str, Any]) -> dict[str, Any] | None: ...


class MemoryUserStore:
    """Thread-safe user store used for local development and tests."""

    def __init__(self) -> None:
        self._users: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    def find_by_email(self, email: str) -> dict[str, Any] | None:
        normalized = email.strip().lower()
        with self._lock:
            for user in self._users.values():
                if user["email"] == normalized:
                    return dict(user)
        return None

    def find_by_id(self, user_id: str) -> dict[str, Any] | None:
        with self._lock:
            user = self._users.get(user_id)
            return dict(user) if user else None

    def create_user(self, user: dict[str, Any]) -> dict[str, Any]:
        email = user["email"].strip().lower()
        with self._lock:
            if any(existing["email"] == email for existing in self._users.values()):
                raise DuplicateEmailError
            stored = {**user, "email": email}
            self._users[stored["id"]] = stored
            return dict(stored)

    def update_user(self, user_id: str, changes: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            user = self._users.get(user_id)
            if user is None:
                return None
            user.update(changes)
            return dict(user)


class MongoUserStore:
    """MongoDB-backed user store for the deployed application."""

    def __init__(self, uri: str, database_name: str = "splitnest") -> None:
        try:
            from pymongo import MongoClient
            from pymongo.errors import DuplicateKeyError
        except ImportError as exc:  # pragma: no cover - depends on deployment setup
            raise RuntimeError(
                "MONGO_URI is set but pymongo is not installed. "
                "Run 'pip install -r src/backend/requirements.txt'."
            ) from exc

        self._duplicate_key_error = DuplicateKeyError
        try:
            self._client = MongoClient(
                uri,
                serverSelectionTimeoutMS=5000,
                connectTimeoutMS=5000,
            )
            self._client.admin.command("ping")
        except Exception as exc:
            if hasattr(self, "_client"):
                self._client.close()
            logger.exception("MongoDB connection/ping failed: %s", exc)
            raise RuntimeError(
                "Could not connect to MongoDB. "
                "Check MONGO_URI, network access, and database credentials."
            ) from exc
        self._users = self._client[database_name]["users"]

    def ensure_indexes(self) -> None:
        """Create required indexes. Safe to call multiple times; logs warnings on conflicts.

        Intentionally not called from the constructor: index management is a
        one-time setup step (flask init-db / python -m backend.scripts.ensure_indexes),
        not part of app boot.
        """
        from pymongo.errors import OperationFailure

        try:
            self._users.create_index("email", unique=True, name="email_unique")
        except OperationFailure as exc:
            logger.warning("Index creation skipped for users.email: %s", exc)

    @staticmethod
    def _to_user(document: dict[str, Any] | None) -> dict[str, Any] | None:
        if document is None:
            return None
        user = dict(document)
        created_at = user.get("created_at", user.get("memberSince"))
        if isinstance(created_at, datetime):
            member_since = created_at.date().isoformat()
        elif created_at:
            member_since = str(created_at)[:10]
        else:
            member_since = ""

        return {
            "id": str(user["_id"]),
            "displayName": user.get("display_name", user.get("displayName", "")),
            "email": user["email"],
            "passwordHash": user.get("hashed_password", user.get("passwordHash", "")),
            "memberSince": member_since,
            "bankName": user.get("bank_name"),
            "accountNumber": user.get("account_number"),
            "accountHolder": user.get("account_holder"),
        }

    @staticmethod
    def _to_document(user: dict[str, Any]) -> dict[str, Any]:
        member_since = date.fromisoformat(user["memberSince"])
        document: dict[str, Any] = {
            "_id": user["id"],
            "display_name": user["displayName"],
            "email": user["email"].strip().lower(),
            "hashed_password": user["passwordHash"],
            "created_at": datetime.combine(
                member_since, time.min, tzinfo=timezone.utc
            ),
        }
        for user_key, doc_key in (
            ("bankName", "bank_name"),
            ("accountNumber", "account_number"),
            ("accountHolder", "account_holder"),
        ):
            value = user.get(user_key)
            if value is not None:
                document[doc_key] = value
        return document

    def find_by_email(self, email: str) -> dict[str, Any] | None:
        return self._to_user(self._users.find_one({"email": email.strip().lower()}))

    def find_by_id(self, user_id: str) -> dict[str, Any] | None:
        return self._to_user(self._users.find_one({"_id": user_id}))

    def create_user(self, user: dict[str, Any]) -> dict[str, Any]:
        document = self._to_document(user)
        try:
            self._users.insert_one(document)
        except self._duplicate_key_error as exc:
            raise DuplicateEmailError from exc
        return {**user, "email": document["email"]}


    def update_user(self, user_id: str, changes: dict[str, Any]) -> dict[str, Any] | None:
        field_names = {
            "displayName": "display_name",
            "passwordHash": "hashed_password",
            "bankName": "bank_name",
            "accountNumber": "account_number",
            "accountHolder": "account_holder",
        }

        mongo_changes: dict[str, Any] = {}
        unset_fields: dict[str, str] = {}

        for key, value in changes.items():
            # Session version is intentionally not persisted.
            if key == "sessionVersion":
                continue

            mongo_key = field_names.get(key, key)

            if key in {"bankName", "accountNumber", "accountHolder"} and value is None:
                unset_fields[mongo_key] = ""
            else:
                mongo_changes[mongo_key] = value

        update: dict[str, Any] = {}

        if mongo_changes:
            update["$set"] = mongo_changes

        if unset_fields:
            update["$unset"] = unset_fields

        if update:
            self._users.update_one({"_id": user_id}, update)

        return self.find_by_id(user_id)



def build_user_store(app: Flask) -> UserStore:
    uri = (app.config.get("MONGO_URI") or "").strip()
    if uri:
        return MongoUserStore(uri, app.config.get("MONGO_DB_NAME", "splitnest"))
    if app.testing or app.config.get("USER_STORE") == "memory":
        return MemoryUserStore()
    raise RuntimeError(
        "MongoDB is not configured. Set MONGO_URI (or MONGO_URI) to persist "
        "accounts, or explicitly set USER_STORE=memory for temporary local data."
    )


class GroupStore(Protocol):
    def create_group(
        self,
        group: dict[str, Any],
        membership: dict[str, Any],
        invitation: dict[str, Any],
    ) -> None: ...

    def find_group(self, group_id: str) -> dict[str, Any] | None: ...

    def find_membership(
        self, group_id: str, user_id: str
    ) -> dict[str, Any] | None: ...

    def find_invitation_for_group(self, group_id: str) -> dict[str, Any] | None: ...

    def find_invitation_by_join_code(self, join_code: str) -> dict[str, Any] | None: ...

    def list_active_memberships(self, group_id: str) -> list[dict[str, Any]]: ...

    def create_membership(self, membership: dict[str, Any]) -> None: ...


class MemoryGroupStore:
    """Thread-safe group store used for local development and tests."""

    def __init__(self) -> None:
        self._groups: dict[str, dict[str, Any]] = {}
        self._memberships: dict[str, dict[str, Any]] = {}
        self._invitations: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    def create_group(
        self,
        group: dict[str, Any],
        membership: dict[str, Any],
        invitation: dict[str, Any],
    ) -> None:
        with self._lock:
            self._groups[group["id"]] = dict(group)
            self._memberships[membership["id"]] = dict(membership)
            self._invitations[invitation["joinCode"]] = dict(invitation)

    def find_group(self, group_id: str) -> dict[str, Any] | None:
        with self._lock:
            group = self._groups.get(group_id)
            return dict(group) if group else None

    def find_membership(
        self, group_id: str, user_id: str
    ) -> dict[str, Any] | None:
        with self._lock:
            for membership in self._memberships.values():
                if (
                    membership["groupId"] == group_id
                    and membership["userId"] == user_id
                    and membership["status"] == "Active"
                ):
                    return dict(membership)
        return None

    def find_invitation_for_group(self, group_id: str) -> dict[str, Any] | None:
        with self._lock:
            for invitation in self._invitations.values():
                if invitation["groupId"] == group_id:
                    return dict(invitation)
        return None

    def find_invitation_by_join_code(self, join_code: str) -> dict[str, Any] | None:
        with self._lock:
            invitation = self._invitations.get(join_code)
            return dict(invitation) if invitation else None

    def list_active_memberships(self, group_id: str) -> list[dict[str, Any]]:
        with self._lock:
            memberships = [
                dict(membership)
                for membership in self._memberships.values()
                if membership["groupId"] == group_id
                and membership["status"] == "Active"
            ]
        return _sort_memberships(memberships)

    def create_membership(self, membership: dict[str, Any]) -> None:
        with self._lock:
            if membership["status"] == "Active" and any(
                existing["groupId"] == membership["groupId"]
                and existing["userId"] == membership["userId"]
                and existing["status"] == "Active"
                for existing in self._memberships.values()
            ):
                raise DuplicateMembershipError
            self._memberships[membership["id"]] = dict(membership)


def _sort_memberships(
    memberships: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return sorted(
        memberships,
        key=lambda membership: (
            0 if membership.get("role") == "Organizer" else 1,
            membership.get("createdAt", ""),
            membership.get("id", ""),
        ),
    )


def _parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _iso_timestamp(value: Any) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    return str(value or "")


class MongoGroupStore:
    """MongoDB-backed group store for the deployed application."""

    def __init__(self, uri: str, database_name: str = "splitnest") -> None:
        try:
            from pymongo import MongoClient
            from pymongo.errors import DuplicateKeyError, OperationFailure
        except ImportError as exc:  # pragma: no cover - depends on deployment setup
            raise RuntimeError(
                "MONGO_URI is set but pymongo is not installed. "
                "Run 'pip install -r src/backend/requirements.txt'."
            ) from exc

        self._duplicate_key_error = DuplicateKeyError
        self._operation_failure = OperationFailure
        try:
            self._client = MongoClient(
                uri,
                serverSelectionTimeoutMS=5000,
                connectTimeoutMS=5000,
            )
            self._client.admin.command("ping")
        except Exception as exc:
            if hasattr(self, "_client"):
                self._client.close()
            logger.exception("MongoDB connection/ping failed: %s", exc)
            raise RuntimeError(
                "Could not connect to MongoDB. "
                "Check MONGO_URI, network access, and database credentials."
            ) from exc
        database = self._client[database_name]
        self._groups = database["groups"]
        self._memberships = database["group_memberships"]
        self._invitations = database["group_invitations"]

    def ensure_indexes(self) -> None:
        """Create required indexes. Safe to call multiple times; logs warnings on conflicts.

        Intentionally not called from the constructor: index management is a
        one-time setup step (flask init-db / python -m backend.scripts.ensure_indexes),
        not part of app boot.
        """
        try:
            self._groups.create_index("creator_id", name="creator_id")
        except self._operation_failure as exc:
            logger.warning("Index creation skipped for groups.creator_id: %s", exc)
        try:
            self._ensure_index(
                self._memberships,
                [("group_id", 1), ("user_id", 1)],
                name="uniq_active_membership",
                error_type=self._operation_failure,
                unique=True,
                partialFilterExpression={"status": "Active"},
            )
        except self._operation_failure as exc:
            logger.warning("Index creation skipped for memberships uniq_active_membership: %s", exc)
        try:
            self._memberships.create_index("user_id", name="user_id")
        except self._operation_failure as exc:
            logger.warning("Index creation skipped for memberships.user_id: %s", exc)
        try:
            self._invitations.create_index("join_code", unique=True, name="join_code_unique")
        except self._operation_failure as exc:
            logger.warning("Index creation skipped for invitations.join_code: %s", exc)
        try:
            self._invitations.create_index("group_id", unique=True, name="group_id_unique")
        except self._operation_failure as exc:
            logger.warning("Index creation skipped for invitations.group_id: %s", exc)

    @staticmethod
    def _ensure_index(
        collection: Any,
        keys: Any,
        *,
        name: str,
        error_type: type[Exception],
        **options: Any,
    ) -> None:
        """Create an index, replacing legacy same-key indexes with other options."""
        wanted = keys if isinstance(keys, list) else [(keys, 1)]
        for existing_name, spec in collection.index_information().items():
            if existing_name in {"_id_", name}:
                continue
            if spec.get("key") == wanted:
                collection.drop_index(existing_name)
        try:
            collection.create_index(keys, name=name, **options)
        except error_type as exc:
            if getattr(exc, "code", None) not in {85, 86}:
                raise
            collection.drop_index(name)
            collection.create_index(keys, name=name, **options)

    @staticmethod
    def _to_group(document: dict[str, Any] | None) -> dict[str, Any] | None:
        if document is None:
            return None
        return {
            "id": str(document["_id"]),
            "name": document.get("display_name", ""),
            "description": document.get("description", ""),
            "creatorId": str(document.get("creator_id", "")),
            "maxMember": int(document.get("max_member", 0)),
            "createdAt": _iso_timestamp(document.get("created_at")),
        }

    @staticmethod
    def _to_membership(document: dict[str, Any] | None) -> dict[str, Any] | None:
        if document is None:
            return None
        return {
            "id": str(document["_id"]),
            "groupId": str(document.get("group_id", "")),
            "userId": str(document.get("user_id", "")),
            "role": document.get("role", "Organizer"),
            "status": document.get("status", "Active"),
            "createdAt": _iso_timestamp(document.get("created_at")),
        }

    @staticmethod
    def _to_invitation(document: dict[str, Any] | None) -> dict[str, Any] | None:
        if document is None:
            return None
        return {
            "joinCode": document.get("join_code", ""),
            "groupId": str(document.get("group_id", "")),
            "durationDays": int(document.get("duration", 0)),
            "createdAt": _iso_timestamp(document.get("created_at")),
        }

    @staticmethod
    def _to_group_document(group: dict[str, Any]) -> dict[str, Any]:
        return {
            "_id": group["id"],
            "creator_id": group["creatorId"],
            "display_name": group["name"],
            "description": group.get("description", ""),
            "max_member": int(group["maxMember"]),
            "created_at": _parse_timestamp(group["createdAt"]),
        }

    @staticmethod
    def _to_membership_document(membership: dict[str, Any]) -> dict[str, Any]:
        return {
            "_id": membership["id"],
            "group_id": membership["groupId"],
            "user_id": membership["userId"],
            "role": membership["role"],
            "status": membership["status"],
            "created_at": _parse_timestamp(membership["createdAt"]),
        }

    @staticmethod
    def _to_invitation_document(invitation: dict[str, Any]) -> dict[str, Any]:
        return {
            "_id": invitation["id"],
            "join_code": invitation["joinCode"],
            "group_id": invitation["groupId"],
            "duration": int(invitation["durationDays"]),
            "created_at": _parse_timestamp(invitation["createdAt"]),
        }

    def create_group(
        self,
        group: dict[str, Any],
        membership: dict[str, Any],
        invitation: dict[str, Any],
    ) -> None:
        with self._client.start_session() as session:
            with session.start_transaction():
                self._groups.insert_one(
                    self._to_group_document(group), session=session
                )
                self._memberships.insert_one(
                    self._to_membership_document(membership), session=session
                )
                self._invitations.insert_one(
                    self._to_invitation_document(invitation), session=session
                )

    def find_group(self, group_id: str) -> dict[str, Any] | None:
        document = self._groups.find_one({"_id": group_id})
        if document is None:
            return None
        group = self._to_group(document)
        group["memberIds"] = [
            str(m["user_id"])
            for m in self._memberships.find(
                {"group_id": group_id, "status": "Active"}
            )
        ]
        return group

    def find_membership(
        self, group_id: str, user_id: str
    ) -> dict[str, Any] | None:
        return self._to_membership(
            self._memberships.find_one(
                {"group_id": group_id, "user_id": user_id, "status": "Active"}
            )
        )

    def find_invitation_for_group(self, group_id: str) -> dict[str, Any] | None:
        return self._to_invitation(
            self._invitations.find_one({"group_id": group_id})
        )

    def find_invitation_by_join_code(self, join_code: str) -> dict[str, Any] | None:
        return self._to_invitation(
            self._invitations.find_one({"join_code": join_code})
        )

    def list_active_memberships(self, group_id: str) -> list[dict[str, Any]]:
        documents = self._memberships.find(
            {"group_id": group_id, "status": "Active"}
        )
        memberships = [
            membership
            for membership in (
                self._to_membership(document) for document in documents
            )
            if membership is not None
        ]
        return _sort_memberships(memberships)

    def create_membership(self, membership: dict[str, Any]) -> None:
        try:
            self._memberships.insert_one(
                self._to_membership_document(membership)
            )
        except self._duplicate_key_error as exc:
            raise DuplicateMembershipError from exc


class ExpenseStore(Protocol):
    def create_expense(
        self,
        expense: dict[str, Any],
        obligations: list[dict[str, Any]],
    ) -> None: ...

    def find_expense(self, expense_id: str) -> dict[str, Any] | None: ...

    def list_expenses(self, group_id: str) -> list[dict[str, Any]]: ...

    def list_obligations_for_expense(
        self, expense_id: str
    ) -> list[dict[str, Any]]: ...

    def update_expense(
        self, expense_id: str, changes: dict[str, Any]
    ) -> dict[str, Any] | None: ...

    def delete_expense(self, expense_id: str) -> None: ...


def _split_shares(amount: int, participant_ids: list[str]) -> dict[str, int]:
    """Split a whole-VND amount equally, distributing leftover dong one by one
    in participant order, matching the frontend split rules."""
    total = max(0, int(amount))
    ids = list(dict.fromkeys(participant_ids))
    if not ids:
        return {}
    base = total // len(ids)
    remainder = total % len(ids)
    return {
        member_id: base + (1 if index < remainder else 0)
        for index, member_id in enumerate(ids)
    }


def _build_obligations(
    expense: dict[str, Any], shares: dict[str, int], now_iso: str
) -> list[dict[str, Any]]:
    import secrets

    paid_by = expense["paidBy"]
    obligations: list[dict[str, Any]] = []
    for member_id in expense["participantIds"]:
        if member_id == paid_by:
            continue
        share = shares.get(member_id, 0)
        obligations.append(
            {
                "id": f"obg_{secrets.token_hex(8)}",
                "expenseId": expense["id"],
                "debtorId": member_id,
                "creditorId": paid_by,
                "amount": share,
                "status": "unpaid",
                "createdAt": now_iso,
            }
        )
    return obligations


class MemoryExpenseStore:
    """Thread-safe expense store used for local development and tests."""

    def __init__(self) -> None:
        self._expenses: dict[str, dict[str, Any]] = {}
        self._obligations: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    def create_expense(
        self,
        expense: dict[str, Any],
        obligations: list[dict[str, Any]],
    ) -> None:
        with self._lock:
            self._expenses[expense["id"]] = dict(expense)
            for obligation in obligations:
                self._obligations[obligation["id"]] = dict(obligation)

    def find_expense(self, expense_id: str) -> dict[str, Any] | None:
        with self._lock:
            expense = self._expenses.get(expense_id)
            return dict(expense) if expense else None

    def list_expenses(self, group_id: str) -> list[dict[str, Any]]:
        with self._lock:
            expenses = [
                dict(expense)
                for expense in self._expenses.values()
                if expense["groupId"] == group_id
            ]
        expenses.sort(
            key=lambda expense: expense.get("createdAt", ""), reverse=True
        )
        return expenses

    def list_obligations_for_expense(
        self, expense_id: str
    ) -> list[dict[str, Any]]:
        with self._lock:
            return [
                dict(obligation)
                for obligation in self._obligations.values()
                if obligation["expenseId"] == expense_id
            ]

    def update_expense(
        self, expense_id: str, changes: dict[str, Any]
    ) -> dict[str, Any] | None:
        with self._lock:
            expense = self._expenses.get(expense_id)
            if expense is None:
                return None
            expense.update(changes)
            self._expenses[expense_id] = expense

            self._obligations = {
                oid: obligation
                for oid, obligation in self._obligations.items()
                if obligation["expenseId"] != expense_id
            }
            shares = _split_shares(
                int(expense["amount"]), list(expense["participantIds"])
            )
            obligations = _build_obligations(
                expense, shares, expense.get("createdAt", "")
            )
            for obligation in obligations:
                self._obligations[obligation["id"]] = dict(obligation)
            return dict(expense)

    def delete_expense(self, expense_id: str) -> None:
        with self._lock:
            self._expenses.pop(expense_id, None)
            self._obligations = {
                oid: obligation
                for oid, obligation in self._obligations.items()
                if obligation["expenseId"] != expense_id
            }


def build_group_store(app: Flask) -> GroupStore:
    uri = (app.config.get("MONGO_URI") or "").strip()
    if uri:
        try:
            return MongoGroupStore(uri, app.config.get("MONGO_DB_NAME", "splitnest"))
        except RuntimeError:
            raise
        except Exception as exc:
            raise RuntimeError(
                "Could not initialize the MongoDB group store. "
                "Check MONGO_URI, network access, and database credentials."
            ) from exc
    if app.testing or app.config.get("USER_STORE") == "memory":
        return MemoryGroupStore()
    raise RuntimeError(
        "MongoDB is not configured. Set MONGO_URI (or MONGO_URI) to persist "
        "groups, or explicitly set USER_STORE=memory for temporary local data."
    )


# API obligation status <-> database status (AGENTS.md obligation enums).
_OBLIGATION_STATUS_TO_DB = {
    "unpaid": "Outstanding",
    "pending": "Pending Confirmation",
    "paid": "Confirmed",
}
_OBLIGATION_STATUS_FROM_DB = {db: api for api, db in _OBLIGATION_STATUS_TO_DB.items()}


class MongoExpenseStore:
    """MongoDB-backed expense store for the deployed application.

    Reuses the existing database connection from ``database.connection``
    instead of creating a new MongoClient.
    """

    def __init__(self) -> None:
        from database.connection import db

        self._expenses = db["expenses"]
        self._obligations = db["repayment_obligations"]
        self._reports = db["repayment_reports"]

    def ensure_indexes(self) -> None:
        """Create required indexes. Safe to call multiple times; logs warnings on conflicts.

        Intentionally not called from the constructor: index management is a
        one-time setup step (flask init-db / python -m backend.scripts.ensure_indexes),
        not part of app boot.
        """
        import logging
        from pymongo.errors import OperationFailure

        logger = logging.getLogger(__name__)
        try:
            self._expenses.create_index([("group_id", 1), ("created_at", 1)], name="group_created")
        except OperationFailure as exc:
            logger.warning("Index creation skipped for expenses (group_id, created_at): %s", exc)
        try:
            self._expenses.create_index("creator_id", name="creator_id")
        except OperationFailure as exc:
            logger.warning("Index creation skipped for expenses.creator_id: %s", exc)
        try:
            self._obligations.create_index(
                [("expense_id", 1), ("debtor_id", 1)], unique=True, name="expense_debtor_unique"
            )
        except OperationFailure as exc:
            logger.warning("Index creation skipped for obligations (expense_id, debtor_id): %s", exc)
        try:
            self._obligations.create_index([("debtor_id", 1), ("status", 1)], name="debtor_status")
        except OperationFailure as exc:
            logger.warning("Index creation skipped for obligations (debtor_id, status): %s", exc)
        try:
            self._reports.create_index(
                [("expense_id", 1), ("debtor_id", 1), ("created_at", 1)], unique=True, name="expense_debtor_created_unique"
            )
        except OperationFailure as exc:
            logger.warning("Index creation skipped for reports (expense_id, debtor_id, created_at): %s", exc)
        try:
            self._reports.create_index([("debtor_id", 1), ("created_at", -1)], name="debtor_created_desc")
        except OperationFailure as exc:
            logger.warning("Index creation skipped for reports (debtor_id, created_at): %s", exc)

    @staticmethod
    def _to_expense(document: dict[str, Any] | None) -> dict[str, Any] | None:
        if document is None:
            return None
        return {
            "id": str(document["_id"]),
            "groupId": str(document.get("group_id", "")),
            "description": document.get("description", ""),
            "amount": int(document.get("total_amount", document.get("amount", 0))),
            "date": document.get("date", ""),
            "paidBy": str(document.get("creditor_id", document.get("paid_by", ""))),
            "participantIds": [
                str(member_id) for member_id in document.get("participant_ids", [])
            ],
            "createdBy": str(document.get("creator_id", document.get("created_by", ""))),
            "createdAt": _iso_timestamp(document.get("created_at")),
            "locked": bool(document.get("locked", False)),
        }

    @staticmethod
    def _to_obligation(document: dict[str, Any] | None) -> dict[str, Any] | None:
        if document is None:
            return None
        raw_status = document.get("status", "Outstanding")
        return {
            "id": str(document["_id"]),
            "expenseId": str(document.get("expense_id", "")),
            "debtorId": str(document.get("debtor_id", "")),
            "creditorId": str(document.get("creditor_id", "")),
            "amount": int(document.get("share_amount", document.get("amount", 0))),
            "status": _OBLIGATION_STATUS_FROM_DB.get(raw_status, raw_status),
            "createdAt": _iso_timestamp(document.get("created_at")),
        }

    @staticmethod
    def _to_expense_document(expense: dict[str, Any]) -> dict[str, Any]:
        return {
            "_id": expense["id"],
            "group_id": expense["groupId"],
            "description": expense["description"],
            "total_amount": Int64(expense["amount"]),
            "date": expense["date"],
            "creditor_id": expense["paidBy"],
            "participant_ids": list(expense["participantIds"]),
            "creator_id": expense["createdBy"],
            "created_at": _parse_timestamp(expense["createdAt"]),
            "locked": bool(expense.get("locked", False)),
        }

    @staticmethod
    def _to_obligation_document(obligation: dict[str, Any]) -> dict[str, Any]:
        return {
            "_id": obligation["id"],
            "expense_id": obligation["expenseId"],
            "debtor_id": obligation["debtorId"],
            "creditor_id": obligation["creditorId"],
            "share_amount": Int64(obligation["amount"]),
            "status": _OBLIGATION_STATUS_TO_DB.get(obligation["status"], "Outstanding"),
            "created_at": _parse_timestamp(obligation["createdAt"]),
        }

    def create_expense(
        self,
        expense: dict[str, Any],
        obligations: list[dict[str, Any]],
    ) -> None:
        self._expenses.insert_one(self._to_expense_document(expense))
        for obligation in obligations:
            self._obligations.insert_one(self._to_obligation_document(obligation))

    def find_expense(self, expense_id: str) -> dict[str, Any] | None:
        return self._to_expense(self._expenses.find_one({"_id": expense_id}))

    def list_expenses(self, group_id: str) -> list[dict[str, Any]]:
        return [
            self._to_expense(document)
            for document in self._expenses.find(
                {"group_id": group_id}
            ).sort("created_at", -1)
        ]

    def list_obligations_for_expense(
        self, expense_id: str
    ) -> list[dict[str, Any]]:
        return [
            self._to_obligation(document)
            for document in self._obligations.find({"expense_id": expense_id})
        ]

    def update_expense(
        self, expense_id: str, changes: dict[str, Any]
    ) -> dict[str, Any] | None:
        expense = self.find_expense(expense_id)
        if expense is None:
            return None
        updated = {**expense, **changes}
        expense_document = self._to_expense_document(updated)
        expense_document.pop("_id", None)
        self._expenses.update_one(
            {"_id": expense_id},
            {"$set": expense_document},
        )
        self._obligations.delete_many({"expense_id": expense_id})
        shares = _split_shares(
            int(updated["amount"]), list(updated["participantIds"])
        )
        obligations = _build_obligations(
            updated, shares, updated.get("createdAt", "")
        )
        for obligation in obligations:
            self._obligations.insert_one(self._to_obligation_document(obligation))
        return self.find_expense(expense_id)

    def delete_expense(self, expense_id: str) -> None:
        self._expenses.delete_one({"_id": expense_id})
        self._obligations.delete_many({"expense_id": expense_id})


def build_expense_store(app: Flask) -> ExpenseStore:
    uri = (app.config.get("MONGO_URI") or "").strip()
    if uri:
        try:
            return MongoExpenseStore()
        except RuntimeError:
            raise
        except Exception as exc:
            raise RuntimeError(
                "Could not initialize the MongoDB expense store. "
                "Check MONGO_URI, network access, and database credentials."
            ) from exc
    if app.testing or app.config.get("USER_STORE") == "memory":
        return MemoryExpenseStore()
    raise RuntimeError(
        "MongoDB is not configured. Set MONGO_URI (or MONGO_URI) to persist "
        "expenses, or explicitly set USER_STORE=memory for temporary local data."
    )
