"""Regression tests for repayment review, leave-group rules, and VietQR generation."""

from __future__ import annotations

from backend.vietqr import build_vietqr_payload, crc16_ccitt_false


def test_crc16_ccitt_false_known_answer():
    # Canonical CRC-16/CCITT-FALSE check value for ASCII "123456789".
    assert crc16_ccitt_false("123456789") == "29B1"


def test_vietqr_payload_is_well_formed_emv_tlv():
    payload = build_vietqr_payload(
        bank_bin="970436", account_number="0123456789", amount=37500,
        description="SplitNest obg_123",
    )
    assert payload.startswith("000201010212")
    assert "38540010A000000727" in payload
    assert "0130000697043601100123456789" not in payload  # guard against wrong BIN length
    assert "0124000697043601100123456789" in payload
    assert "0208QRIBFTTA" in payload
    assert "53037045405375005802VN" in payload
    assert "0817SplitNest obg_123" in payload
    assert payload[-4:] == crc16_ccitt_false(payload[:-4])


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register(client, name: str, email: str, password: str = "password123") -> dict:
    resp = client.post(
        "/api/auth/register",
        json={"displayName": name, "email": email, "password": password},
    )
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


def _create_three_member_group(client):
    owner = _register(client, "Owner", "owner@example.com")
    creditor = _register(client, "Creditor", "creditor@example.com")
    debtor = _register(client, "Debtor", "debtor@example.com")

    grp_resp = client.post(
        "/api/groups",
        json={"name": "Da Lat Trip", "description": "Weekend"},
        headers=_auth(owner["token"]),
    )
    assert grp_resp.status_code == 201
    group = grp_resp.get_json()["group"]
    join_code = group["invitation"]["joinCode"]

    for user in (creditor, debtor):
        join_resp = client.post(
            f"/api/invitations/{join_code}/join",
            headers=_auth(user["token"]),
        )
        assert join_resp.status_code == 201

    return owner, creditor, debtor, group


def _create_expense(client, payer_token: str, group_id: str, paid_by: str, participants: list[str], amount: int = 100000):
    resp = client.post(
        f"/api/groups/{group_id}/expenses",
        json={
            "description": "Dinner",
            "amount": amount,
            "date": "2026-11-15",
            "paidBy": paid_by,
            "participantIds": participants,
        },
        headers=_auth(payer_token),
    )
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()["expense"]


def test_creditor_not_organizer_decides_repayment_and_rejection_reason_persists(client):
    owner, creditor, debtor, group = _create_three_member_group(client)
    expense = _create_expense(
        client,
        creditor["token"],
        group["id"],
        creditor["user"]["id"],
        [creditor["user"]["id"], debtor["user"]["id"]],
        amount=120000,
    )
    obligation_id = expense["obligations"][0]["id"]

    # Debtor submits repayment report
    rpt_resp = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=_auth(debtor["token"]),
    )
    assert rpt_resp.status_code == 201
    report_id = rpt_resp.get_json()["report"]["id"]

    # Group organizer (who is NOT the creditor) cannot confirm or reject
    org_confirm = client.post(
        f"/api/groups/{group['id']}/repayment-reports/{report_id}/confirm",
        headers=_auth(owner["token"]),
    )
    assert org_confirm.status_code == 403

    # Creditor rejects with a reason
    rej_resp = client.post(
        f"/api/groups/{group['id']}/repayment-reports/{report_id}/reject",
        json={"reason": "No matching transfer in Vietcombank yet."},
        headers=_auth(creditor["token"]),
    )
    assert rej_resp.status_code == 200
    assert rej_resp.get_json()["report"]["status"] == "rejected"
    assert rej_resp.get_json()["report"]["rejectionReason"] == "No matching transfer in Vietcombank yet."
    assert rej_resp.get_json()["debt"]["status"] == "unpaid"

    # Debtor sees rejection reason in GET /debts and can resubmit
    debts_resp = client.get(f"/api/groups/{group['id']}/debts", headers=_auth(debtor["token"]))
    assert debts_resp.status_code == 200
    debt = debts_resp.get_json()["debts"][0]
    assert debt["status"] == "unpaid"
    assert debt["debtorName"] == "Debtor"
    assert debt["creditorName"] == "Creditor"
    assert debt["latestReport"]["status"] == "rejected"
    assert debt["latestReport"]["rejectionReason"] == "No matching transfer in Vietcombank yet."

    # Duplicate reject fails with 409
    dup_rej = client.post(
        f"/api/groups/{group['id']}/repayment-reports/{report_id}/reject",
        headers=_auth(creditor["token"]),
    )
    assert dup_rej.status_code == 409

    # Debtor resubmits and creditor confirms
    rpt2 = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=_auth(debtor["token"]),
    )
    assert rpt2.status_code == 201
    report2_id = rpt2.get_json()["report"]["id"]

    conf_resp = client.post(
        f"/api/groups/{group['id']}/repayment-reports/{report2_id}/confirm",
        headers=_auth(creditor["token"]),
    )
    assert conf_resp.status_code == 200
    assert conf_resp.get_json()["debt"]["status"] == "paid"

    # Duplicate confirm fails with 409
    dup_conf = client.post(
        f"/api/groups/{group['id']}/repayment-reports/{report2_id}/confirm",
        headers=_auth(creditor["token"]),
    )
    assert dup_conf.status_code == 409


def test_leave_group_blocked_by_unsettled_or_pending_debts_and_allowed_when_settled(client):
    owner, creditor, debtor, group = _create_three_member_group(client)
    expense = _create_expense(
        client,
        creditor["token"],
        group["id"],
        creditor["user"]["id"],
        [creditor["user"]["id"], debtor["user"]["id"]],
        amount=80000,
    )
    obligation_id = expense["obligations"][0]["id"]

    # Debtor with unpaid debt cannot leave
    leave_unpaid = client.delete(
        f"/api/groups/{group['id']}/members/{debtor['user']['id']}",
        headers=_auth(debtor["token"]),
    )
    assert leave_unpaid.status_code == 409
    assert "unsettled debts" in leave_unpaid.get_json()["error"]["message"].lower()

    # A creditor's unpaid receivable does not block leaving; the organizer
    # cannot leave their own group under any circumstances.

    # Debtor submits repayment -> pending -> still cannot leave
    rpt = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=_auth(debtor["token"]),
    )
    assert rpt.status_code == 201
    leave_pending = client.delete(
        f"/api/groups/{group['id']}/members/{debtor['user']['id']}",
        headers=_auth(debtor["token"]),
    )
    assert leave_pending.status_code == 409
    assert "pending" in leave_pending.get_json()["error"]["message"].lower()

    # Creditor confirms -> settled -> now debtor CAN leave
    conf = client.post(
        f"/api/groups/{group['id']}/repayment-reports/{rpt.get_json()['report']['id']}/confirm",
        headers=_auth(creditor["token"]),
    )
    assert conf.status_code == 200

    leave_ok = client.delete(
        f"/api/groups/{group['id']}/members/{debtor['user']['id']}",
        headers=_auth(debtor["token"]),
    )
    assert leave_ok.status_code == 200

    # Leaving member no longer appears in active members and loses access
    members_resp = client.get(f"/api/groups/{group['id']}/members", headers=_auth(owner["token"]))
    assert members_resp.status_code == 200
    member_ids = [m["userId"] for m in members_resp.get_json()["members"]]
    assert debtor["user"]["id"] not in member_ids

    denied = client.get(f"/api/groups/{group['id']}/debts", headers=_auth(debtor["token"]))
    assert denied.status_code == 403


def test_vietqr_generation_privacy_validation_and_payload(client):
    banks_resp = client.get("/api/vietqr/banks")
    assert banks_resp.status_code == 200
    assert any(b["bin"] == "970436" and b["shortName"] == "Vietcombank" for b in banks_resp.get_json()["banks"])

    owner, creditor, debtor, group = _create_three_member_group(client)
    expense = _create_expense(
        client,
        creditor["token"],
        group["id"],
        creditor["user"]["id"],
        [creditor["user"]["id"], debtor["user"]["id"]],
        amount=75000,
    )
    obligation_id = expense["obligations"][0]["id"]
    url = f"/api/groups/{group['id']}/debts/{obligation_id}/vietqr"

    # Missing bank details
    missing_resp = client.post(url, headers=_auth(debtor["token"]))
    assert missing_resp.status_code == 400
    assert missing_resp.get_json()["error"]["code"] == "missing_bank_details"

    # Creditor saves unsupported bank
    client.put(
        "/api/users/me/bank-details",
        json={"bankName": "Unknown Mars Bank", "accountNumber": "12345678", "accountHolder": "CREDITOR"},
        headers=_auth(creditor["token"]),
    )
    unsupported_resp = client.post(url, headers=_auth(debtor["token"]))
    assert unsupported_resp.status_code == 400
    assert unsupported_resp.get_json()["error"]["code"] == "unsupported_bank"

    # Creditor saves valid Vietcombank details
    client.put(
        "/api/users/me/bank-details",
        json={"bankName": "Vietcombank", "accountNumber": "0123456789", "accountHolder": "NGUYEN VAN B"},
        headers=_auth(creditor["token"]),
    )

    # Unrelated group member (owner) cannot access creditor bank details via VietQR
    owner_resp = client.post(url, headers=_auth(owner["token"]))
    assert owner_resp.status_code == 403
    assert "0123456789" not in owner_resp.get_data(as_text=True)

    # Debtor generates VietQR
    qr_resp = client.post(
        url,
        json={"description": "Tra tien an toi"},
        headers=_auth(debtor["token"]),
    )
    assert qr_resp.status_code == 200
    vietqr = qr_resp.get_json()["vietqr"]
    payload = vietqr["payload"]
    assert payload.startswith("000201")
    assert "A000000727" in payload
    assert "970436" in payload
    assert "0123456789" in payload
    assert "5303704" in payload
    assert vietqr["amount"] == 37500
    assert "540537500" in payload
    assert "Tra tien an toi" in payload
    assert payload[-4:] == crc16_ccitt_false(payload[:-4])

    # Debt must NOT be marked paid just because VietQR was generated
    debts_resp = client.get(f"/api/groups/{group['id']}/debts", headers=_auth(debtor["token"]))
    assert debts_resp.get_json()["debts"][0]["status"] == "unpaid"


def test_organizer_cannot_leave_own_group_with_unpaid_receivable(client):
    # The organizer paid an expense, so a member owes the organizer.
    # The organizer cannot leave their own group under any circumstances.
    owner, creditor, debtor, group = _create_three_member_group(client)
    _create_expense(
        client,
        owner["token"],
        group["id"],
        owner["user"]["id"],
        [owner["user"]["id"], debtor["user"]["id"]],
        amount=80000,
    )

    leave = client.delete(
        f"/api/groups/{group['id']}/members/{owner['user']['id']}",
        headers=_auth(owner["token"]),
    )
    assert leave.status_code == 409, leave.get_json()

    members_resp = client.get(f"/api/groups/{group['id']}/members", headers=_auth(debtor["token"]))
    member_ids = [m["userId"] for m in members_resp.get_json()["members"]]
    assert owner["user"]["id"] in member_ids


def test_organizer_can_leave_group_they_created_alone(client):
    # A solo organizer may leave their own group when there are no other
    # active members and no unsettled debts.
    owner = _register(client, "Solo Owner", "solo-owner@example.com")
    grp_resp = client.post(
        "/api/groups",
        json={"name": "Solo Trip", "description": ""},
        headers=_auth(owner["token"]),
    )
    assert grp_resp.status_code == 201
    group = grp_resp.get_json()["group"]

    leave = client.delete(
        f"/api/groups/{group['id']}/members/{owner['user']['id']}",
        headers=_auth(owner["token"]),
    )
    assert leave.status_code == 200, leave.get_json()


def test_solo_organizer_with_unsettled_debt_cannot_leave(client):
    # Organizer creates a group, a member joins, then the member leaves after
    # creating an expense the organizer still owes. The organizer is now the
    # solo member but has an unsettled debt, so leaving must be rejected.
    owner = _register(client, "Owner", "owner@example.com")
    debtor = _register(client, "Debtor", "debtor@example.com")

    grp_resp = client.post(
        "/api/groups",
        json={"name": "Trip", "description": ""},
        headers=_auth(owner["token"]),
    )
    assert grp_resp.status_code == 201
    group = grp_resp.get_json()["group"]
    join_code = group["invitation"]["joinCode"]

    join_resp = client.post(
        f"/api/invitations/{join_code}/join", headers=_auth(debtor["token"])
    )
    assert join_resp.status_code == 201

    # Debtor pays; organizer owes the debtor.
    expense = _create_expense(
        client,
        debtor["token"],
        group["id"],
        debtor["user"]["id"],
        [debtor["user"]["id"], owner["user"]["id"]],
        amount=80000,
    )
    obligation_id = expense["obligations"][0]["id"]

    # The member (debtor) is the creditor here, so money owed TO them does not
    # block their own leaving. The organizer becomes the solo member.
    member_leaves = client.delete(
        f"/api/groups/{group['id']}/members/{debtor['user']['id']}",
        headers=_auth(debtor["token"]),
    )
    assert member_leaves.status_code == 200

    # Solo organizer with an unsettled debt cannot leave.
    leave = client.delete(
        f"/api/groups/{group['id']}/members/{owner['user']['id']}",
        headers=_auth(owner["token"]),
    )
    assert leave.status_code == 409, leave.get_json()
    assert "unsettled debts" in leave.get_json()["error"]["message"].lower()

    # The organizer is still the only active member.
    members = client.get(f"/api/groups/{group['id']}/members", headers=_auth(owner["token"])).get_json()["members"]
    assert [m["userId"] for m in members] == [owner["user"]["id"]]


def test_organizer_cannot_remove_member_with_unsettled_debts(client):
    owner, creditor, debtor, group = _create_three_member_group(client)
    expense = _create_expense(
        client,
        creditor["token"],
        group["id"],
        creditor["user"]["id"],
        [creditor["user"]["id"], debtor["user"]["id"]],
        amount=80000,
    )
    obligation_id = expense["obligations"][0]["id"]

    # Debtor still owes money: the organizer cannot remove them yet.
    blocked_unpaid = client.delete(
        f"/api/groups/{group['id']}/members/{debtor['user']['id']}",
        headers=_auth(owner["token"]),
    )
    assert blocked_unpaid.status_code == 409
    assert "unsettled debts" in blocked_unpaid.get_json()["error"]["message"].lower()

    # A pending repayment confirmation blocks removal too.
    rpt = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=_auth(debtor["token"]),
    )
    assert rpt.status_code == 201
    blocked_pending = client.delete(
        f"/api/groups/{group['id']}/members/{debtor['user']['id']}",
        headers=_auth(owner["token"]),
    )
    assert blocked_pending.status_code == 409
    assert "pending" in blocked_pending.get_json()["error"]["message"].lower()

    # Once settled, the organizer can remove the member.
    conf = client.post(
        f"/api/groups/{group['id']}/repayment-reports/{rpt.get_json()['report']['id']}/confirm",
        headers=_auth(creditor["token"]),
    )
    assert conf.status_code == 200

    removed = client.delete(
        f"/api/groups/{group['id']}/members/{debtor['user']['id']}",
        headers=_auth(owner["token"]),
    )
    assert removed.status_code == 200, removed.get_json()
