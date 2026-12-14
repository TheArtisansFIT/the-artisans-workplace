"""Shared authorization policy for group-scoped operations."""

from flask import current_app

from .errors import ApiError


def get_group_store():
    return current_app.extensions["group_store"]


def require_group(group_id: str) -> dict:
    group = get_group_store().find_group(group_id)
    if group is None:
        raise ApiError(404, "Group not found.", "not_found")
    return group


def require_member(group_id: str, actor_id: str, *, message="You are not an active member of this group.") -> dict:
    membership = get_group_store().find_membership(group_id, actor_id)
    if membership is None or membership["status"] != "Active":
        raise ApiError(403, message, "forbidden")
    return membership


def require_role(group_id: str, actor_id: str, role: str, *, message: str) -> dict:
    membership = require_member(group_id, actor_id)
    if membership["role"] != role:
        raise ApiError(403, message, "forbidden")
    return membership


def require_group_expense(expense: dict | None, group_id: str) -> dict:
    if expense is None or expense["groupId"] != group_id:
        raise ApiError(404, "Expense not found.", "not_found")
    return expense


def require_expense_creator(expense: dict, actor_id: str, *, action: str) -> None:
    if expense["createdBy"] != actor_id:
        raise ApiError(403, f"Only the expense creator can {action} it.", "forbidden")


class RepaymentNotFound(Exception):
    """The obligation or report does not exist in the requested group."""


class RepaymentForbidden(Exception):
    """The actor is not the debtor or creditor required for the operation."""


def require_repayment_actor(expense, debt, group_id, actor_id, role):
    """Check the records read within the caller's lock or transaction."""
    if expense is None or debt is None or expense["groupId"] != group_id:
        raise RepaymentNotFound
    if debt[role] != actor_id:
        raise RepaymentForbidden
