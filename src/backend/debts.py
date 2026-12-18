"""Group debt views and repayment reports (UC-12 through UC-14)."""

import secrets
from datetime import datetime, timezone

from flask import Blueprint, current_app, g, jsonify, request

from .auth import login_required
from .access_control import RepaymentForbidden, RepaymentNotFound, require_group, require_member
from .errors import ApiError, validation_error
from .store import (
    ExpenseStore,
    RepaymentStateConflict,
)
from .vietqr import build_vietqr_payload, resolve_bank, sanitize_account_number, sanitize_description

debts_bp = Blueprint("debts", __name__, url_prefix="/api/groups")


def _store() -> ExpenseStore:
    return current_app.extensions["expense_store"]


def _actor(group_id):
    require_group(group_id)
    actor_id = g.current_user["id"]
    require_member(group_id, actor_id)
    return actor_id


def _user_names(user_store, user_ids):
    """Resolve display names for the given user IDs in a single batch when possible.

    Returns {user_id: displayName}. Users missing from the store (or a store that
    is not configured) simply yield no entry, so callers get ``None`` for them,
    matching the previous per-ID ``find_by_id`` behavior.
    """
    names: dict[str, str] = {}
    if not user_ids or user_store is None:
        return names
    find_by_ids = getattr(user_store, "find_by_ids", None)
    if find_by_ids is not None:
        for user in find_by_ids(user_ids):
            if user:
                names[user["id"]] = user.get("displayName")
        return names
    for user_id in user_ids:
        user = user_store.find_by_id(user_id)
        if user:
            names[user_id] = user.get("displayName")
    return names


def _public_debt(group_id, debt, report, names):
    return {
        "groupId": group_id,
        **{key: debt[key] for key in (
            "id", "expenseId", "debtorId", "creditorId", "amount", "status", "createdAt",
        )},
        "debtorName": names.get(debt["debtorId"]),
        "creditorName": names.get(debt["creditorId"]),
        "latestReport": _report_summary(report) if report else None,
    }


def _report_summary(report):
    summary = {key: report[key] for key in ("id", "status", "createdAt", "decidedAt")}
    if report.get("rejectionReason"):
        summary["rejectionReason"] = report["rejectionReason"]
    return summary


def _settlement_response(group_id, report, debt, status):
    user_store = current_app.extensions.get("user_store")
    names = _user_names(user_store, {debt["debtorId"], debt["creditorId"]})
    return jsonify(
        report={
            **_report_summary(report),
            "groupId": group_id,
            **{key: debt[key] for key in ("expenseId", "debtorId", "creditorId", "amount")},
        },
        debt=_public_debt(group_id, debt, report, names),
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
    user_store = current_app.extensions.get("user_store")
    ids = {debt["debtorId"] for debt in debts} | {debt["creditorId"] for debt in debts}
    names = _user_names(user_store, ids)
    summary = {"youOwe": 0, "owedToYou": 0, "pendingCount": 0}
    for debt in debts:
        if debt["status"] != "paid":
            key = "youOwe" if debt["debtorId"] == actor else "owedToYou"
            summary[key] += debt["amount"]
        if debt["status"] == "pending":
            summary["pendingCount"] += 1
    return jsonify(
        debts=[_public_debt(group_id, debt, debt["latestReport"], names) for debt in debts],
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


def _decide(group_id, report_id, decision, rejection_reason=None):
    actor = _actor(group_id)
    report, debt = _transition(
        _store().decide_repayment_report, group_id, actor, report_id, decision,
        datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        rejection_reason,
    )
    return _settlement_response(group_id, report, debt, 200)


@debts_bp.post("/<group_id>/repayment-reports/<report_id>/confirm")
@login_required
def confirm_repayment(group_id, report_id):
    return _decide(group_id, report_id, "confirmed")


@debts_bp.post("/<group_id>/repayment-reports/<report_id>/reject")
@login_required
def reject_repayment(group_id, report_id):
    reason = None
    if request.get_data():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ApiError(400, "Send a JSON object in the request body.", "invalid_request")
        raw_reason = data.get("reason")
        if raw_reason is not None:
            if not isinstance(raw_reason, str):
                raise validation_error({"reason": "Enter a valid rejection reason."})
            cleaned = raw_reason.strip()
            if len(cleaned) > 200:
                raise validation_error({"reason": "Use 200 characters or fewer."})
            reason = cleaned or None
    return _decide(group_id, report_id, "rejected", reason)


@debts_bp.post("/<group_id>/debts/<obligation_id>/vietqr")
@login_required
def generate_vietqr(group_id, obligation_id):
    actor = _actor(group_id)
    debt = _store().find_debt_for_group(group_id, obligation_id)
    if debt is None:
        raise ApiError(404, "Debt or repayment report not found.", "not_found")
    if actor not in (debt["debtorId"], debt["creditorId"]):
        raise ApiError(403, "You cannot generate a payment QR for this debt.", "forbidden")
    if debt["status"] == "paid":
        raise ApiError(409, "This debt is already settled.", "conflict")

    description = f"SplitNest {debt['id']}"
    raw_body = request.get_data()
    if raw_body:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ApiError(400, "Send a JSON object in the request body.", "invalid_request")
        raw_desc = data.get("description")
        if raw_desc is not None:
            if not isinstance(raw_desc, str):
                raise validation_error({"description": "Enter a valid transfer description."})
            if len(raw_desc.strip()) > 100:
                raise validation_error({"description": "Use 100 characters or fewer."})
            if raw_desc.strip():
                description = raw_desc.strip()

    creditor = current_app.extensions["user_store"].find_by_id(debt["creditorId"])
    if creditor is None:
        raise ApiError(404, "Creditor account not found.", "not_found")

    bank_name = (creditor.get("bankName") or "").strip()
    account_number = sanitize_account_number(creditor.get("accountNumber"))
    account_holder = (creditor.get("accountHolder") or "").strip()
    if not bank_name or not account_number or not account_holder:
        raise ApiError(
            400,
            "The receiver has not saved complete bank details yet.",
            "missing_bank_details",
        )

    bank = resolve_bank(bank_name)
    if bank is None:
        raise ApiError(
            400,
            f"The receiver's bank ({bank_name}) is not supported for VietQR generation.",
            "unsupported_bank",
        )

    clean_description = sanitize_description(description, fallback=f"SplitNest {debt['id']}")
    try:
        payload = build_vietqr_payload(
            bank_bin=bank["bin"],
            account_number=account_number,
            amount=debt["amount"],
            description=clean_description,
        )
    except ValueError as exc:
        raise ApiError(400, str(exc), "validation_error") from exc

    return jsonify(
        vietqr={
            "payload": payload,
            "bankName": bank["shortName"],
            "bankCode": bank["code"],
            "bankBin": bank["bin"],
            "accountNumber": account_number,
            "accountHolder": account_holder,
            "amount": debt["amount"],
            "currency": "VND",
            "description": clean_description,
            "obligationId": debt["id"],
            "groupId": group_id,
        }
    ), 200
