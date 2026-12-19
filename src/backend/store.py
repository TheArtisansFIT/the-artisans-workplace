"""Memory and MongoDB persistence for the SplitNest API."""

from __future__ import annotations

import threading
from datetime import date, datetime, time, timezone
from typing import Any, Protocol
from bson.int64 import Int64
from pymongo.errors import DuplicateKeyError
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

from database.expense_shares import expense_share_document

from .errors import ApiError
from .expense_rules import require_non_payer
from .access_control import RepaymentNotFound, require_repayment_actor
from .split_calculator import calculate_shares


class DuplicateEmailError(Exception):
    """Raised when a registration uses an email address that already exists."""


class DuplicateMembershipError(Exception):
    """Raised when a user already has an active membership in a group."""


class GroupCapacityError(Exception):
    """The group has no available membership slots."""


class RepaymentStateConflict(Exception):
    """The requested repayment transition is no longer available."""


class ExpenseLockedError(Exception):
    """An expense with a repayment report cannot be changed."""


class UserStore(Protocol):
    def find_by_email(self, email: str) -> dict[str, Any] | None: ...

    def find_by_id(self, user_id: str) -> dict[str, Any] | None: ...

    def find_by_ids(self, user_ids: list[str]) -> list[dict[str, Any]]: ...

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

    def find_by_ids(self, user_ids: list[str]) -> list[dict[str, Any]]:
        with self._lock:
            wanted = set(user_ids)
            return [
                dict(user) for user_id, user in self._users.items() if user_id in wanted
            ]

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

    def __init__(self, uri: str | None = None, database_name: str = "splitnest", *, db=None) -> None:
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
            if db is None:
                self._client = MongoClient(uri, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000)
                self._client.admin.command("ping")
                database = self._client[database_name]
            else:
                self._client = db.client
                database = db
            self._users = database["users"]
        except Exception as exc:
            if db is None and hasattr(self, "_client"):
                self._client.close()
            raise RuntimeError(
                "Could not connect to MongoDB or access the users collection. "
                "Check MONGO_URI, network access, and database credentials."
            ) from exc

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

    def find_by_ids(self, user_ids: list[str]) -> list[dict[str, Any]]:
        documents = self._users.find({"_id": {"$in": list(user_ids)}})
        return [self._to_user(document) for document in documents]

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

    def create_membership(
        self, membership: dict[str, Any], *, enforce_capacity: bool = False
    ) -> None: ...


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
            if group is None:
                return None
            return {
                **group,
                "memberIds": [
                    membership["userId"]
                    for membership in self.list_active_memberships(group_id)
                ],
            }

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

    def create_membership(
        self, membership: dict[str, Any], *, enforce_capacity: bool = False
    ) -> None:
        with self._lock:
            if membership["status"] == "Active" and any(
                existing["groupId"] == membership["groupId"]
                and existing["userId"] == membership["userId"]
                and existing["status"] == "Active"
                for existing in self._memberships.values()
            ):
                raise DuplicateMembershipError
            if enforce_capacity:
                group_id = membership["groupId"]
                if len(self.list_active_memberships(group_id)) >= self._groups[group_id]["maxMember"]:
                    raise GroupCapacityError
            self._memberships[membership["id"]] = dict(membership)

    def remove_membership(
        self, group_id: str, user_id: str, status: str = "Left"
    ) -> bool:
        """Deactivate a membership. Soft-deletes so the audit trail is kept.

        ``status`` is ``"Left"`` when the member leaves themselves and
        ``"Removed"`` when an organizer removes another member, matching the
        membership status enum.
        """
        with self._lock:
            for membership_id, membership in list(self._memberships.items()):
                if (
                    membership["groupId"] == group_id
                    and membership["userId"] == user_id
                    and membership["status"] == "Active"
                ):
                    membership["status"] = status
                    self._memberships[membership_id] = dict(membership)
                    return True
        return False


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

    def __init__(self, uri: str | None = None, database_name: str = "splitnest", *, db=None) -> None:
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
            if db is None:
                self._client = MongoClient(uri, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000)
                self._client.admin.command("ping")
                database = self._client[database_name]
            else:
                self._client = db.client
                database = db
            self._groups = database["groups"]
            self._memberships = database["group_memberships"]
            self._invitations = database["group_invitations"]
        except Exception as exc:
            if db is None and hasattr(self, "_client"):
                self._client.close()
            raise RuntimeError(
                "Could not connect to MongoDB or access the group collections. "
                "Check MONGO_URI, network access, and database credentials."
            ) from exc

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

    def create_membership(
        self, membership: dict[str, Any], *, enforce_capacity: bool = False
    ) -> None:
        document = self._to_membership_document(membership)

        def admit(session):
            # Write the same group document on every admission so concurrent
            # transactions cannot both claim a slot from the same snapshot.
            group_id = document["group_id"]
            group = self._groups.find_one_and_update(
                {"_id": group_id}, {"$inc": {"membership_revision": 1}}, session=session
            )
            if group is None:
                raise KeyError(group_id)
            active = {"group_id": group_id, "status": "Active"}
            if self._memberships.find_one({**active, "user_id": document["user_id"]}, session=session):
                raise DuplicateMembershipError
            if self._memberships.count_documents(active, session=session) >= group["max_member"]:
                raise GroupCapacityError
            self._memberships.insert_one(document, session=session)

        try:
            if enforce_capacity:
                with self._client.start_session() as session:
                    session.with_transaction(admit, write_concern=WriteConcern("majority"))
            else:
                self._memberships.insert_one(document)
        except self._duplicate_key_error as exc:
            raise DuplicateMembershipError from exc

    def remove_membership(
        self, group_id: str, user_id: str, status: str = "Left"
    ) -> bool:
        """Deactivate a membership. Soft-deletes so the audit trail is kept.

        ``status`` is ``"Left"`` when the member leaves themselves and
        ``"Removed"`` when an organizer removes another member, matching the
        membership status enum and the collection validator.
        """
        result = self._memberships.update_one(
            {"group_id": group_id, "user_id": user_id, "status": "Active"},
            {"$set": {"status": status}},
        )
        return result.modified_count > 0


ExpenseSnapshot = tuple[dict[str, Any], list[dict[str, Any]]]


class ExpenseStore(Protocol):
    def create_expense(
        self,
        expense: dict[str, Any],
    ) -> ExpenseSnapshot: ...

    def find_expense(self, expense_id: str) -> dict[str, Any] | None: ...

    def find_expense_with_obligations(self, expense_id: str) -> ExpenseSnapshot | None: ...

    def list_expenses(self, group_id: str) -> list[dict[str, Any]]: ...

    def list_obligations_for_expense(
        self, expense_id: str
    ) -> list[dict[str, Any]]: ...

    def update_expense(
        self, expense_id: str, changes: dict[str, Any]
    ) -> ExpenseSnapshot | None: ...

    def delete_expense(self, expense_id: str) -> bool: ...

    def find_debt_for_group(self, group_id: str, obligation_id: str) -> dict | None: ...

    def list_debts_for_member(self, group_id: str, actor_id: str) -> list[dict]: ...

    def has_reports_for_expense(self, expense_id: str) -> bool: ...

    def create_repayment_report(
        self, group_id: str, actor_id: str, obligation_id: str, report: dict
    ) -> tuple[dict, dict]: ...

    def decide_repayment_report(
        self,
        group_id: str,
        actor_id: str,
        report_id: str,
        decision: str,
        decided_at: str,
        rejection_reason: str | None = None,
    ) -> tuple[dict, dict]: ...


def _report_key(record):
    return record["expenseId"], record["debtorId"]


def _debt_rows(debts, reports):
    latest = {}
    pending = {}
    for report in reports:
        key = _report_key(report)
        if report["status"] == "pending":
            pending[key] = report
        previous = latest.get(key)
        if previous is None or (report["createdAt"], report["id"]) > (
            previous["createdAt"], previous["id"]
        ):
            latest[key] = report
    rows = []
    for debt in sorted(debts, key=lambda d: (d["createdAt"], d["id"]), reverse=True):
        reports_by_key = pending if debt["status"] == "pending" else latest
        report = reports_by_key.get(_report_key(debt))
        rows.append({**debt, "latestReport": dict(report) if report else None})
    return rows


def _build_obligations(
    expense: dict[str, Any], shares: dict[str, int], now_iso: str
) -> list[dict[str, Any]]:
    import secrets

    paid_by = expense["paidBy"]
    obligations: list[dict[str, Any]] = []
    for member_id, share in shares.items():
        if member_id == paid_by:
            continue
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


def _allocate_expense(expense: dict[str, Any]) -> ExpenseSnapshot:
    require_non_payer(expense["paidBy"], expense["participantIds"])
    shares = calculate_shares(expense["amount"], expense["participantIds"])
    return (
        {**expense, "shares": [{"participantId": member, "amount": amount} for member, amount in shares.items()]},
        _build_obligations(expense, shares, expense["createdAt"]),
    )


class MemoryExpenseStore:
    """Thread-safe expense store used for local development and tests."""

    def __init__(self) -> None:
        self._expenses: dict[str, dict[str, Any]] = {}
        self._obligations: dict[str, dict[str, Any]] = {}
        self._reports: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    def create_expense(
        self,
        expense: dict[str, Any],
    ) -> ExpenseSnapshot:
        with self._lock:
            expense, obligations = _allocate_expense(expense)
            self._expenses[expense["id"]] = self._copy_expense(expense)
            for obligation in obligations:
                self._obligations[obligation["id"]] = dict(obligation)
            return expense, obligations

    @staticmethod
    def _copy_expense(expense):
        return {**expense, "participantIds": list(expense["participantIds"]),
                "shares": [dict(share) for share in expense["shares"]]}

    def find_expense(self, expense_id: str) -> dict[str, Any] | None:
        with self._lock:
            expense = self._expenses.get(expense_id)
            return self._copy_expense(expense) if expense else None

    def find_expense_with_obligations(self, expense_id: str) -> ExpenseSnapshot | None:
        with self._lock:
            expense = self._expenses.get(expense_id)
            if expense is None:
                return None
            return self._copy_expense(expense), self.list_obligations_for_expense(expense_id)

    def list_expenses(self, group_id: str) -> list[dict[str, Any]]:
        with self._lock:
            expenses = [
                self._copy_expense(expense)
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
    ) -> ExpenseSnapshot | None:
        with self._lock:
            expense = self._expenses.get(expense_id)
            if expense is None:
                return None
            self._require_unlocked(expense)
            expense, obligations = _allocate_expense({**expense, **changes})

            self._expenses[expense_id] = self._copy_expense(expense)
            self._obligations = {
                oid: obligation
                for oid, obligation in self._obligations.items()
                if obligation["expenseId"] != expense_id
            }
            for obligation in obligations:
                self._obligations[obligation["id"]] = dict(obligation)
            return expense, obligations

    def delete_expense(self, expense_id: str) -> bool:
        with self._lock:
            expense = self._expenses.get(expense_id)
            if expense is None:
                return False
            self._require_unlocked(expense)
            self._expenses.pop(expense_id, None)
            self._obligations = {
                oid: obligation
                for oid, obligation in self._obligations.items()
                if obligation["expenseId"] != expense_id
            }
            return True

    def has_reports_for_expense(self, expense_id: str) -> bool:
        with self._lock:
            return any(r["expenseId"] == expense_id for r in self._reports.values())

    def _require_unlocked(self, expense):
        if expense.get("locked") or self.has_reports_for_expense(expense["id"]):
            raise ExpenseLockedError

    def find_debt_for_group(self, group_id: str, obligation_id: str) -> dict | None:
        with self._lock:
            debt = self._obligations.get(obligation_id)
            if debt is None:
                return None
            expense = self._expenses.get(debt["expenseId"])
            if expense is None or expense["groupId"] != group_id:
                return None
            return dict(debt)

    def list_debts_for_member(self, group_id, actor_id):
        with self._lock:
            debts = [
                debt for debt in self._obligations.values()
                if self._expenses[debt["expenseId"]]["groupId"] == group_id
                and actor_id in (debt["debtorId"], debt["creditorId"])
            ]
            keys = {_report_key(debt) for debt in debts}
            return _debt_rows(debts, (r for r in self._reports.values() if _report_key(r) in keys))

    def create_repayment_report(self, group_id, actor_id, obligation_id, report):
        with self._lock:
            debt = self._obligations.get(obligation_id)
            expense = self._expenses.get(debt["expenseId"]) if debt else None
            require_repayment_actor(expense, debt, group_id, actor_id, "debtorId")
            if debt["status"] != "unpaid" or any(
                r["status"] == "pending" and _report_key(r) == _report_key(debt)
                for r in self._reports.values()
            ):
                raise RepaymentStateConflict
            if report["id"] in self._reports:
                raise ValueError("Duplicate repayment report ID")
            report = {
                **report,
                "expenseId": debt["expenseId"],
                "debtorId": actor_id,
                "status": "pending",
                "decidedAt": None,
            }
            debt = {**debt, "status": "pending"}
            self._reports[report["id"]] = report
            self._obligations[obligation_id] = debt
            self._expenses[expense["id"]] = {**expense, "locked": True}
            return dict(report), dict(debt)

    def decide_repayment_report(
        self, group_id, actor_id, report_id, decision, decided_at, rejection_reason=None
    ):
        with self._lock:
            report = self._reports.get(report_id)
            expense = self._expenses.get(report["expenseId"]) if report else None
            debt = next((d for d in self._obligations.values()
                         if report and _report_key(d) == _report_key(report)), None)
            require_repayment_actor(expense, debt, group_id, actor_id, "creditorId")
            if report["status"] != "pending" or debt["status"] != "pending":
                raise RepaymentStateConflict
            updated_report = {**report, "status": decision, "decidedAt": decided_at}
            if decision == "rejected" and rejection_reason:
                updated_report["rejectionReason"] = rejection_reason
            report = updated_report
            debt = {**debt, "status": _DECISION_DEBT_STATUS[decision]}
            self._reports[report_id] = report
            self._obligations[debt["id"]] = debt
            return dict(report), dict(debt)


# API obligation status <-> database status (AGENTS.md obligation enums).
_OBLIGATION_STATUS_TO_DB = {
    "unpaid": "Outstanding",
    "pending": "Pending Confirmation",
    "paid": "Confirmed",
}
_OBLIGATION_STATUS_FROM_DB = {db: api for api, db in _OBLIGATION_STATUS_TO_DB.items()}
_REPORT_STATUS_TO_DB = {s.lower(): s for s in ("Pending", "Confirmed", "Rejected")}
_REPORT_STATUS_FROM_DB = {db: api for api, db in _REPORT_STATUS_TO_DB.items()}
_DECISION_DEBT_STATUS = {"confirmed": "paid", "rejected": "unpaid"}
_PENDING_REPORT_INDEX = "uniq_pending_repayment_report"


class MongoExpenseStore:
    """MongoDB-backed expense store using the configured database."""

    def __init__(self, db) -> None:
        self._client = db.client
        self._expenses = db["expenses"]
        self._shares = db["expense_shares"]
        self._obligations = db["repayment_obligations"]
        self._reports = db["repayment_reports"]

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
    ) -> ExpenseSnapshot:
        expense, obligations = _allocate_expense(expense)

        def write(session):
            self._expenses.insert_one(self._to_expense_document(expense), session=session)
            self._insert_shares(expense, session)
            self._insert_obligations(obligations, session)
            return expense, obligations

        return self._transaction(write)

    def _insert_shares(self, expense, session):
        self._shares.insert_many(
            [expense_share_document(expense["id"], share["participantId"], share["amount"])
             for share in expense["shares"]], session=session,
        )

    def _attach_shares(self, expenses, session):
        if not expenses:
            return
        by_id = {expense["id"]: expense for expense in expenses}
        for expense in expenses:
            expense["shares"] = []
        for row in self._shares.find({"expense_id": {"$in": list(by_id)}}, session=session):
            by_id[row["expense_id"]]["shares"].append(
                {"participantId": row["participant_id"], "amount": int(row["share_amount"])}
            )
        for expense in expenses:
            expense["shares"].sort(key=lambda share: share["participantId"])
            if ({share["participantId"] for share in expense["shares"]} != set(expense["participantIds"])
                    or sum(share["amount"] for share in expense["shares"]) != expense["amount"]):
                raise ApiError(503, "Expense shares are unavailable.", "database_unavailable")

    def _transaction(self, operation):
        with self._client.start_session() as session:
            return session.with_transaction(
                operation, read_concern=ReadConcern("snapshot"), write_concern=WriteConcern("majority")
            )

    def _insert_obligations(self, obligations, session):
        if obligations:
            self._obligations.insert_many(
                [self._to_obligation_document(o) for o in obligations], session=session
            )

    def find_expense(self, expense_id: str) -> dict[str, Any] | None:
        return self._to_expense(self._expenses.find_one({"_id": expense_id}))

    def find_expense_with_obligations(self, expense_id: str) -> ExpenseSnapshot | None:
        def read(session):
            expense = self._to_expense(self._expenses.find_one({"_id": expense_id}, session=session))
            if expense is None:
                return None
            self._attach_shares([expense], session)
            return expense, self.list_obligations_for_expense(expense_id, session=session)

        return self._transaction(read)

    def list_expenses(self, group_id: str) -> list[dict[str, Any]]:
        def read(session):
            expenses = [self._to_expense(document) for document in self._expenses.find(
                {"group_id": group_id}, session=session,
            ).sort("created_at", -1)]
            self._attach_shares(expenses, session)
            return expenses

        return self._transaction(read)

    def list_obligations_for_expense(
        self, expense_id: str, *, session=None
    ) -> list[dict[str, Any]]:
        return [
            self._to_obligation(document)
            for document in self._obligations.find({"expense_id": expense_id}, session=session)
        ]

    def update_expense(
        self, expense_id: str, changes: dict[str, Any]
    ) -> ExpenseSnapshot | None:
        def write(session):
            expense = self._find_unlocked_expense(expense_id, session)
            if expense is None:
                return None
            updated, obligations = _allocate_expense({**expense, **changes})
            document = self._to_expense_document(updated)
            document.pop("_id")
            result = self._expenses.update_one(
                {"_id": expense_id, "locked": {"$ne": True}},
                {"$set": document}, session=session,
            )
            if result.matched_count != 1:
                raise ExpenseLockedError
            self._obligations.delete_many({"expense_id": expense_id}, session=session)
            self._shares.delete_many({"expense_id": expense_id}, session=session)
            self._insert_shares(updated, session)
            self._insert_obligations(obligations, session)
            return updated, obligations

        return self._transaction(write)

    def delete_expense(self, expense_id: str) -> bool:
        def write(session):
            if self._find_unlocked_expense(expense_id, session) is None:
                return False
            result = self._expenses.delete_one(
                {"_id": expense_id, "locked": {"$ne": True}}, session=session
            )
            if result.deleted_count != 1:
                raise ExpenseLockedError
            self._obligations.delete_many({"expense_id": expense_id}, session=session)
            self._shares.delete_many({"expense_id": expense_id}, session=session)
            return True

        return self._transaction(write)

    def has_reports_for_expense(self, expense_id: str, *, session=None) -> bool:
        return self._reports.find_one(
            {"expense_id": expense_id}, {"_id": 1}, session=session
        ) is not None

    def _find_unlocked_expense(self, expense_id, session):
        expense = self._to_expense(self._expenses.find_one({"_id": expense_id}, session=session))
        if expense and (expense["locked"] or self.has_reports_for_expense(expense_id, session=session)):
            raise ExpenseLockedError
        return expense

    @staticmethod
    def _to_report(document):
        report = {
            "id": document["_id"], "expenseId": document["expense_id"],
            "debtorId": document["debtor_id"],
            "status": _REPORT_STATUS_FROM_DB[document["status"]],
            "createdAt": _iso_timestamp(document["created_at"]),
            "decidedAt": _iso_timestamp(document["decided_at"]) if document.get("decided_at") else None,
        }
        if document.get("rejection_reason"):
            report["rejectionReason"] = document["rejection_reason"]
        return report

    @staticmethod
    def _to_report_document(report):
        document = {
            "_id": report["id"], "expense_id": report["expenseId"],
            "debtor_id": report["debtorId"], "status": _REPORT_STATUS_TO_DB[report["status"]],
            "created_at": _parse_timestamp(report["createdAt"]),
        }
        if report.get("decidedAt"):
            document["decided_at"] = _parse_timestamp(report["decidedAt"])
        if report.get("rejectionReason"):
            document["rejection_reason"] = report["rejectionReason"]
        return document

    def find_debt_for_group(self, group_id: str, obligation_id: str) -> dict | None:
        def read(session):
            debt = self._to_obligation(self._obligations.find_one({"_id": obligation_id}, session=session))
            expense = self._repayment_expense(debt, session)
            if debt is None or expense is None or expense["groupId"] != group_id:
                return None
            return debt

        return self._transaction(read)

    def list_debts_for_member(self, group_id, actor_id):
        def read(session):
            expense_ids = [doc["_id"] for doc in self._expenses.find(
                {"group_id": group_id}, {"_id": 1}, session=session
            )]
            if not expense_ids:
                return []
            debts = [self._to_obligation(doc) for doc in self._obligations.find({
                "expense_id": {"$in": expense_ids},
                "$or": [{"debtor_id": actor_id}, {"creditor_id": actor_id}],
            }, session=session)]
            debtors_by_expense = {}
            for debt in debts:
                debtors_by_expense.setdefault(debt["expenseId"], []).append(debt["debtorId"])
            if not debtors_by_expense:
                return []
            reports = self._reports.find({"$or": [
                {"expense_id": expense_id, "debtor_id": {"$in": debtor_ids}}
                for expense_id, debtor_ids in debtors_by_expense.items()
            ]}, session=session)
            return _debt_rows(debts, (self._to_report(doc) for doc in reports))

        return self._transaction(read)

    def create_repayment_report(self, group_id, actor_id, obligation_id, report):
        def write(session):
            debt = self._to_obligation(self._obligations.find_one({"_id": obligation_id}, session=session))
            expense = self._repayment_expense(debt, session)
            require_repayment_actor(expense, debt, group_id, actor_id, "debtorId")
            pair = {"expense_id": debt["expenseId"], "debtor_id": actor_id}
            if debt["status"] != "unpaid" or self._reports.find_one(
                {**pair, "status": "Pending"}, session=session
            ):
                raise RepaymentStateConflict
            lock = self._expenses.update_one(
                {"_id": expense["id"], "group_id": group_id},
                {"$set": {"locked": True}}, session=session,
            )
            if lock.matched_count != 1:
                raise RepaymentStateConflict
            self._transition_obligation(debt["id"], "unpaid", "pending", session)
            document = self._to_report_document({
                **report, "expenseId": debt["expenseId"], "debtorId": actor_id,
                "status": "pending", "decidedAt": None,
            })
            self._reports.insert_one(document, session=session)
            return self._to_report(document), {**debt, "status": "pending"}

        try:
            return self._transaction(write)
        except DuplicateKeyError as exc:
            details = exc.details or {}
            if f"index: {_PENDING_REPORT_INDEX} " in details.get("errmsg", ""):
                raise RepaymentStateConflict from exc
            raise

    def decide_repayment_report(
        self, group_id, actor_id, report_id, decision, decided_at, rejection_reason=None
    ):
        def write(session):
            document = self._reports.find_one({"_id": report_id}, session=session)
            if document is None:
                raise RepaymentNotFound
            debt = self._to_obligation(self._obligations.find_one({
                "expense_id": document["expense_id"], "debtor_id": document["debtor_id"],
            }, session=session))
            require_repayment_actor(self._repayment_expense(debt, session), debt,
                                     group_id, actor_id, "creditorId")
            if document["status"] != "Pending" or debt["status"] != "pending":
                raise RepaymentStateConflict
            changes = {"status": _REPORT_STATUS_TO_DB[decision],
                       "decided_at": _parse_timestamp(decided_at)}
            if decision == "rejected" and rejection_reason:
                changes["rejection_reason"] = rejection_reason
            result = self._reports.update_one(
                {"_id": report_id, "status": "Pending"}, {"$set": changes}, session=session
            )
            if result.matched_count != 1:
                raise RepaymentStateConflict
            status = _DECISION_DEBT_STATUS[decision]
            self._transition_obligation(debt["id"], "pending", status, session)
            return self._to_report({**document, **changes}), {**debt, "status": status}

        return self._transaction(write)

    def _repayment_expense(self, debt, session):
        if debt is None:
            return None
        return self._to_expense(self._expenses.find_one({"_id": debt["expenseId"]}, session=session))

    def _transition_obligation(self, obligation_id, expected, status, session):
        result = self._obligations.update_one(
            {"_id": obligation_id, "status": _OBLIGATION_STATUS_TO_DB[expected]},
            {"$set": {"status": _OBLIGATION_STATUS_TO_DB[status]}}, session=session,
        )
        if result.matched_count != 1:
            raise RepaymentStateConflict
