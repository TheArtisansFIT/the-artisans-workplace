"""Group debt views and repayment reports (UC-12 through UC-14)."""

import secrets
from datetime import datetime, timezone

from flask import Blueprint, current_app, g, jsonify, request

from .auth import login_required
from .errors import ApiError, validation_error
from .groups import _require_active_membership, _require_group
from .store import (
    ExpenseStore,
    RepaymentForbidden,
    RepaymentNotFound,
    RepaymentStateConflict,
)

debts_bp = Blueprint("debts", __name__, url_prefix="/api/groups")


def _store() -> ExpenseStore:
    return current_app.extensions["expense_store"]


def _actor(group_id):
    _require_group(group_id)
    actor_id = g.current_user["id"]
    _require_active_membership(group_id, actor_id)
    return actor_id


def _public_debt(group_id, debt, report):
    return {
        "groupId": group_id,
        **{key: debt[key] for key in (
            "id", "expenseId", "debtorId", "creditorId", "amount", "status", "createdAt",
        )},
        "latestReport": _report_summary(report) if report else None,
    }


def _report_summary(report):
    return {key: report[key] for key in ("id", "status", "createdAt", "decidedAt")}


def _settlement_response(group_id, report, debt, status):
    return jsonify(
        report={
            **_report_summary(report),
            "groupId": group_id,
            **{key: debt[key] for key in ("expenseId", "debtorId", "creditorId", "amount")},
        },
        debt=_public_debt(group_id, debt, report),
    ), status


def _transition(operation, *args):
    try:
        return operation(*args)
    except RepaymentNotFound as exc:
        raise ApiError(404, "Debt or repayment report not found.", "not_found") from exc
    except RepaymentForbidden as exc:
        raise ApiError(403, "You cannot perform this repayment action.", "forbidden") from exc
    except RepaymentStateConflict as exc:
        raise ApiError(409, "This repayment action is no longer available.", "conflict") from exc


@debts_bp.get("/<group_id>/debts")
@login_required
def list_debts(group_id):
    actor = _actor(group_id)
    debts = _store().list_debts_for_member(group_id, actor)
    summary = {"youOwe": 0, "owedToYou": 0, "pendingCount": 0}
    for debt in debts:
        if debt["status"] != "paid":
            key = "youOwe" if debt["debtorId"] == actor else "owedToYou"
            summary[key] += debt["amount"]
        if debt["status"] == "pending":
            summary["pendingCount"] += 1
    return jsonify(
        debts=[_public_debt(group_id, debt, debt["latestReport"]) for debt in debts],
        summary=summary,
    )


@debts_bp.post("/<group_id>/debts/<obligation_id>/repayment-reports")
@login_required
def report_repayment(group_id, obligation_id):
    actor = _actor(group_id)
    if request.stream.read(1):
        raise validation_error({"body": "Send an empty body to report the full repayment."})
    report, debt = _transition(_store().create_repayment_report, group_id, actor, obligation_id, {
        "id": f"rpt_{secrets.token_hex(8)}",
        "createdAt": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
    })
    return _settlement_response(group_id, report, debt, 201)


def _decide(group_id, report_id, decision):
    actor = _actor(group_id)
    report, debt = _transition(
        _store().decide_repayment_report, group_id, actor, report_id, decision,
        datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
    )
    return _settlement_response(group_id, report, debt, 200)


@debts_bp.post("/<group_id>/repayment-reports/<report_id>/confirm")
@login_required
def confirm_repayment(group_id, report_id):
    return _decide(group_id, report_id, "confirmed")


@debts_bp.post("/<group_id>/repayment-reports/<report_id>/reject")
@login_required
def reject_repayment(group_id, report_id):
    return _decide(group_id, report_id, "rejected")
