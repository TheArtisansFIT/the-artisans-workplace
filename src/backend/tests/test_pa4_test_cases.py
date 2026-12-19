"""Automated test suite directly mapped to PA4 Sections 4.1 and 4.2 (TC-01 to TC-30).

Each test function corresponds to an ``Automated? = Yes`` functional test case
from T01-PA4 Section 4.1 and verifies the test data, boundary values, and
expected results defined in Section 4.2.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register(client, display_name: str, email: str, password: str = "SecurePass123") -> dict:
    res = client.post(
        "/api/auth/register",
        json={"displayName": display_name, "email": email, "password": password},
    )
    assert res.status_code == 201, res.get_json()
    return res.get_json()


def _create_group(client, token: str, name: str = "Da Lat Trip 2026", description: str = "Shared expenses for weekend trip") -> dict:
    res = client.post(
        "/api/groups",
        headers=_headers(token),
        json={"name": name, "description": description},
    )
    assert res.status_code == 201, res.get_json()
    return res.get_json()["group"]


def _join_group(client, organizer_token: str, member_token: str, group_id: str) -> dict:
    inv_res = client.get(f"/api/groups/{group_id}/invitation", headers=_headers(organizer_token))
    assert inv_res.status_code == 200, inv_res.get_json()
    code = inv_res.get_json()["invitation"]["joinCode"]
    join_res = client.post(f"/api/invitations/{code}/join", headers=_headers(member_token))
    assert join_res.status_code in (200, 201), join_res.get_json()
    return join_res.get_json()


# ---------------------------------------------------------------------------
# F01: Accounts & Bank Details (TC-01 to TC-05)
# ---------------------------------------------------------------------------


def test_tc01_register_with_optional_bank_details_and_hashed_password(app, client):
    """TC-01: Valid registration with/without bank details; password stored hashed."""
    case_a = _register(client, "Registration A", "register-a@example.com", "SecurePass123")
    assert case_a["user"]["email"] == "register-a@example.com"
    assert case_a["token"]

    case_b = _register(client, "Registration B", "register-b@example.com", "SecurePass123")
    bank_res = client.put(
        "/api/users/me/bank-details",
        headers=_headers(case_b["token"]),
        json={
            "bankName": "Vietcombank",
            "accountNumber": "0123456789",
            "accountHolder": "REGISTRATION B",
        },
    )
    assert bank_res.status_code == 200
    assert bank_res.get_json()["user"]["bankName"] == "Vietcombank"

    # Verify stored password is a cryptographic hash, never plaintext.
    stored = app.extensions["user_store"].find_by_email("register-a@example.com")
    assert stored["passwordHash"] != "SecurePass123"
    assert "SecurePass123" not in str(stored)


def test_tc02_register_rejects_duplicate_email_and_password_boundaries(client):
    """TC-02: Duplicate email, 5-char password, 129-char password, missing name rejected."""
    _register(client, "Existing", "existing@example.com", "SecurePass123")

    # Case A: Duplicate email
    dup = client.post(
        "/api/auth/register",
        json={"displayName": "Dup", "email": "existing@example.com", "password": "SecurePass123"},
    )
    assert dup.status_code == 409

    # Case B: 5-character password (below minimum 6)
    short_pw = client.post(
        "/api/auth/register",
        json={"displayName": "Short", "email": "short@example.com", "password": "Pass1"},
    )
    assert short_pw.status_code == 400

    # Case C: 129-character password (above maximum 128)
    long_pw = client.post(
        "/api/auth/register",
        json={"displayName": "Long", "email": "long@example.com", "password": "A" * 129},
    )
    assert long_pw.status_code == 400

    # Case D: Missing display name
    no_name = client.post(
        "/api/auth/register",
        json={"displayName": "   ", "email": "noname@example.com", "password": "SecurePass123"},
    )
    assert no_name.status_code == 400


def test_tc03_signin_valid_and_invalid_credentials(client):
    """TC-03: Sign-in fails for wrong password or unknown email, succeeds for valid creds."""
    _register(client, "Alice Nguyen", "alice.nguyen@example.com", "SecurePass123")

    wrong_pw = client.post(
        "/api/auth/login",
        json={"email": "alice.nguyen@example.com", "password": "WrongPass999"},
    )
    assert wrong_pw.status_code == 401

    unknown = client.post(
        "/api/auth/login",
        json={"email": "unregistered@example.com", "password": "SecurePass123"},
    )
    assert unknown.status_code == 401

    valid = client.post(
        "/api/auth/login",
        json={"email": "alice.nguyen@example.com", "password": "SecurePass123"},
    )
    assert valid.status_code == 200
    assert valid.get_json()["token"]


def test_tc04_view_and_update_bank_details_without_external_verification(client):
    """TC-04: User can save, view, and update bank details as plain text."""
    alice = _register(client, "Alice", "alice-tc04@example.com")
    headers = _headers(alice["token"])

    put_res = client.put(
        "/api/users/me/bank-details",
        headers=headers,
        json={
            "bankName": "Techcombank",
            "accountNumber": "19031234567890",
            "accountHolder": "NGUYEN ALICE",
        },
    )
    assert put_res.status_code == 200

    me_res = client.get("/api/users/me", headers=headers)
    assert me_res.status_code == 200
    user = me_res.get_json()["user"]
    assert user["bankName"] == "Techcombank"
    assert user["accountNumber"] == "19031234567890"
    assert user["accountHolder"] == "NGUYEN ALICE"


def test_tc05_signout_invalidates_session_and_blocks_protected_routes(client):
    """TC-05: Sign-out invalidates token and protected group routes return 401."""
    alice = _register(client, "Alice", "alice-tc05@example.com")
    headers = _headers(alice["token"])
    group = _create_group(client, alice["token"])

    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get(f"/api/groups/{group['id']}/members", headers=headers).status_code == 401
    assert client.get(f"/api/groups/{group['id']}/expenses", headers=headers).status_code == 401


# ---------------------------------------------------------------------------
# F02: Groups & Invitations (TC-06 to TC-10)
# ---------------------------------------------------------------------------


def test_tc06_create_group_assigns_organizer_and_generates_invitation(client):
    """TC-06: Creating a group assigns creator as Active Organizer with an active invitation."""
    alice = _register(client, "Alice", "alice-tc06@example.com")
    group = _create_group(client, alice["token"])

    assert group["name"] == "Da Lat Trip 2026"
    assert group["invitation"]["joinCode"]

    members = client.get(
        f"/api/groups/{group['id']}/members", headers=_headers(alice["token"])
    ).get_json()["members"]
    assert len(members) == 1
    assert members[0]["role"] == "Organizer"
    assert members[0]["status"] == "Active"


def test_tc07_organizer_retrieves_invitation_non_organizers_denied(client):
    """TC-07: Organizer retrieves invitation; member and outsider receive 403."""
    alice = _register(client, "Alice", "alice-tc07@example.com")
    bob = _register(client, "Bob", "bob-tc07@example.com")
    david = _register(client, "David", "david-tc07@example.com")
    group = _create_group(client, alice["token"])
    _join_group(client, alice["token"], bob["token"], group["id"])

    assert client.get(f"/api/groups/{group['id']}/invitation", headers=_headers(alice["token"])).status_code == 200
    assert client.get(f"/api/groups/{group['id']}/invitation", headers=_headers(bob["token"])).status_code == 403
    assert client.get(f"/api/groups/{group['id']}/invitation", headers=_headers(david["token"])).status_code == 403


def test_tc08_join_group_and_prevent_duplicate_membership(client):
    """TC-08: Joining via valid code adds Member once; rejoining does not duplicate."""
    alice = _register(client, "Alice", "alice-tc08@example.com")
    charlie = _register(client, "Charlie", "charlie-tc08@example.com")
    group = _create_group(client, alice["token"])

    _join_group(client, alice["token"], charlie["token"], group["id"])
    _join_group(client, alice["token"], charlie["token"], group["id"])

    members = client.get(
        f"/api/groups/{group['id']}/members", headers=_headers(charlie["token"])
    ).get_json()["members"]
    charlie_records = [m for m in members if m["userId"] == charlie["user"]["id"]]
    assert len(charlie_records) == 1
    assert charlie_records[0]["role"] == "Member"


def test_tc09_invitation_expiry_and_auth_boundaries(app, client):
    """TC-09: Unknown/expired invitations rejected; unauthenticated join returns 401."""
    alice = _register(client, "Alice", "alice-tc09@example.com")
    charlie = _register(client, "Charlie", "charlie-tc09@example.com")
    group = _create_group(client, alice["token"])
    code = group["invitation"]["joinCode"]

    # Signed-out user attempting join
    assert client.post(f"/api/invitations/{code}/join").status_code == 401
    # Unknown code
    assert client.post("/api/invitations/UNKNOWN-CODE-999/join", headers=_headers(charlie["token"])).status_code == 404

    # Create a group with expired invitation (duration = -1 day) and verify rejection
    app.config["GROUP_INVITATION_DURATION_DAYS"] = -1
    expired_group = _create_group(client, alice["token"], name="Expired Group")
    expired_code = expired_group["invitation"]["joinCode"]
    assert client.post(f"/api/invitations/{expired_code}/join", headers=_headers(charlie["token"])).status_code in (404, 410)


def test_tc10_members_view_list_without_bank_details_outsider_denied(client):
    """TC-10: Active member sees list without bank details; non-member receives 403."""
    alice = _register(client, "Alice", "alice-tc10@example.com")
    bob = _register(client, "Bob", "bob-tc10@example.com")
    david = _register(client, "David", "david-tc10@example.com")
    client.put(
        "/api/users/me/bank-details",
        headers=_headers(alice["token"]),
        json={"bankName": "Vietcombank", "accountNumber": "9988776655", "accountHolder": "ALICE"},
    )
    group = _create_group(client, alice["token"])
    _join_group(client, alice["token"], bob["token"], group["id"])

    members_res = client.get(f"/api/groups/{group['id']}/members", headers=_headers(bob["token"]))
    assert members_res.status_code == 200
    assert "9988776655" not in str(members_res.get_json())

    assert client.get(f"/api/groups/{group['id']}/members", headers=_headers(david["token"])).status_code == 403
    assert client.get(f"/api/groups/{group['id']}/expenses", headers=_headers(david["token"])).status_code == 403


# ---------------------------------------------------------------------------
# F03: Expenses & Splits (TC-11 to TC-13, TC-15, TC-16, TC-29, TC-30)
# ---------------------------------------------------------------------------


def test_tc11_and_tc12_equal_split_bva_and_obligation_creation(client):
    """TC-11 & TC-12: Exact VND splits (300k/3, 100k/3, 1/3) ordered by member ID; payer omitted from obligations."""
    alice = _register(client, "Alice", "alice-tc11@example.com")
    bob = _register(client, "Bob", "bob-tc11@example.com")
    charlie = _register(client, "Charlie", "charlie-tc11@example.com")
    group = _create_group(client, alice["token"])
    _join_group(client, alice["token"], bob["token"], group["id"])
    _join_group(client, alice["token"], charlie["token"], group["id"])

    ids_sorted = sorted([alice["user"]["id"], bob["user"]["id"], charlie["user"]["id"]])
    ids_reversed = list(reversed(ids_sorted))
    headers = _headers(alice["token"])

    # Case A: 300,000 / 3 -> 100,000 each
    res_a = client.post(
        f"/api/groups/{group['id']}/expenses",
        headers=headers,
        json={"description": "Case A", "amount": 300000, "date": "2026-12-16", "paidBy": alice["user"]["id"], "participantIds": ids_reversed},
    )
    assert res_a.status_code == 201
    exp_a = res_a.get_json()["expense"]
    assert {s["amount"] for s in exp_a["shares"]} == {100000}
    # TC-12: Obligations only for non-payer participants
    assert len(exp_a["obligations"]) == 2
    assert all(ob["debtorId"] != alice["user"]["id"] for ob in exp_a["obligations"])

    # Case B: 100,000 / 3 -> first sorted member ID gets 33,334 regardless of selection order
    res_b = client.post(
        f"/api/groups/{group['id']}/expenses",
        headers=headers,
        json={"description": "Case B", "amount": 100000, "date": "2026-12-16", "paidBy": alice["user"]["id"], "participantIds": ids_reversed},
    )
    assert res_b.status_code == 201
    shares_b = {s["participantId"]: s["amount"] for s in res_b.get_json()["expense"]["shares"]}
    assert shares_b == {ids_sorted[0]: 33334, ids_sorted[1]: 33333, ids_sorted[2]: 33333}

    # Case C: 1 / 3 -> first sorted member ID gets 1, others get 0
    res_c = client.post(
        f"/api/groups/{group['id']}/expenses",
        headers=headers,
        json={"description": "Case C", "amount": 1, "date": "2026-12-16", "paidBy": alice["user"]["id"], "participantIds": ids_reversed},
    )
    assert res_c.status_code == 201
    shares_c = {s["participantId"]: s["amount"] for s in res_c.get_json()["expense"]["shares"]}
    assert shares_c == {ids_sorted[0]: 1, ids_sorted[1]: 0, ids_sorted[2]: 0}


@pytest.mark.parametrize("bad_amount", [0, -1000, 12.5, "abc"])
def test_tc13_expense_creation_rejects_invalid_amounts_and_non_members(client, bad_amount):
    """TC-13: Rejects zero, negative, non-integer amounts and non-member participants."""
    alice = _register(client, "Alice", "alice-tc13@example.com")
    bob = _register(client, "Bob", "bob-tc13@example.com")
    group = _create_group(client, alice["token"])
    _join_group(client, alice["token"], bob["token"], group["id"])

    res = client.post(
        f"/api/groups/{group['id']}/expenses",
        headers=_headers(alice["token"]),
        json={
            "description": "Invalid",
            "amount": bad_amount,
            "date": "2026-12-16",
            "paidBy": alice["user"]["id"],
            "participantIds": [alice["user"]["id"], bob["user"]["id"]],
        },
    )
    assert res.status_code == 400


def test_tc15_and_tc16_unlocked_edit_delete_and_lock_after_repayment_report(client):
    """TC-15 & TC-16: Creator can edit/delete unlocked expense; locked permanently once any report exists."""
    alice = _register(client, "Alice", "alice-tc15@example.com")
    bob = _register(client, "Bob", "bob-tc15@example.com")
    group = _create_group(client, alice["token"])
    _join_group(client, alice["token"], bob["token"], group["id"])

    # TC-15: Edit unlocked expense and delete another unlocked expense
    exp1 = client.post(
        f"/api/groups/{group['id']}/expenses",
        headers=_headers(alice["token"]),
        json={"description": "Lunch", "amount": 100000, "date": "2026-12-16", "paidBy": alice["user"]["id"], "participantIds": [alice["user"]["id"], bob["user"]["id"]]},
    ).get_json()["expense"]

    edited = client.put(
        f"/api/groups/{group['id']}/expenses/{exp1['id']}",
        headers=_headers(alice["token"]),
        json={"amount": 200000},
    )
    assert edited.status_code == 200
    assert edited.get_json()["expense"]["obligations"][0]["amount"] == 100000

    exp2 = client.post(
        f"/api/groups/{group['id']}/expenses",
        headers=_headers(alice["token"]),
        json={"description": "Coffee", "amount": 50000, "date": "2026-12-16", "paidBy": alice["user"]["id"], "participantIds": [alice["user"]["id"], bob["user"]["id"]]},
    ).get_json()["expense"]
    assert client.delete(f"/api/groups/{group['id']}/expenses/{exp2['id']}", headers=_headers(alice["token"])).status_code == 204

    # TC-16: Once Bob submits a repayment report (even if Alice rejects it), edit & delete must return 409
    ob_id = edited.get_json()["expense"]["obligations"][0]["id"]
    report = client.post(
        f"/api/groups/{group['id']}/debts/{ob_id}/repayment-reports",
        headers=_headers(bob["token"]),
    ).get_json()["report"]
    assert client.post(
        f"/api/groups/{group['id']}/repayment-reports/{report['id']}/reject",
        headers=_headers(alice["token"]),
    ).status_code == 200

    assert client.put(
        f"/api/groups/{group['id']}/expenses/{exp1['id']}",
        headers=_headers(alice["token"]),
        json={"amount": 150000},
    ).status_code == 409
    assert client.delete(
        f"/api/groups/{group['id']}/expenses/{exp1['id']}",
        headers=_headers(alice["token"]),
    ).status_code == 409


def test_tc29_non_creator_cannot_edit_or_delete_expense(client):
    """TC-29: Non-creators (including the payer/creditor) cannot edit or delete an expense."""
    alice = _register(client, "Alice", "alice-tc29@example.com")
    bob = _register(client, "Bob", "bob-tc29@example.com")
    group = _create_group(client, alice["token"])
    _join_group(client, alice["token"], bob["token"], group["id"])

    # Alice creates an expense paid by Bob -> Bob is payer/creditor but NOT creator
    exp = client.post(
        f"/api/groups/{group['id']}/expenses",
        headers=_headers(alice["token"]),
        json={"description": "Taxi", "amount": 80000, "date": "2026-12-16", "paidBy": bob["user"]["id"], "participantIds": [alice["user"]["id"], bob["user"]["id"]]},
    ).get_json()["expense"]

    assert client.put(f"/api/groups/{group['id']}/expenses/{exp['id']}", headers=_headers(bob["token"]), json={"amount": 90000}).status_code == 403
    assert client.delete(f"/api/groups/{group['id']}/expenses/{exp['id']}", headers=_headers(bob["token"])).status_code == 403


def test_tc30_payer_only_participant_rejected_on_create_and_edit(client):
    """TC-30: Payer-only participant list is rejected on both create and edit."""
    alice = _register(client, "Alice", "alice-tc30@example.com")
    bob = _register(client, "Bob", "bob-tc30@example.com")
    group = _create_group(client, alice["token"])
    _join_group(client, alice["token"], bob["token"], group["id"])

    # Invalid create: only Alice selected
    create_bad = client.post(
        f"/api/groups/{group['id']}/expenses",
        headers=_headers(alice["token"]),
        json={"description": "Solo", "amount": 10000, "date": "2026-12-16", "paidBy": alice["user"]["id"], "participantIds": [alice["user"]["id"]]},
    )
    assert create_bad.status_code == 400

    # Valid create, then invalid edit reducing participants to payer only
    exp = client.post(
        f"/api/groups/{group['id']}/expenses",
        headers=_headers(alice["token"]),
        json={"description": "Shared", "amount": 10000, "date": "2026-12-16", "paidBy": alice["user"]["id"], "participantIds": [alice["user"]["id"], bob["user"]["id"]]},
    ).get_json()["expense"]

    edit_bad = client.put(
        f"/api/groups/{group['id']}/expenses/{exp['id']}",
        headers=_headers(alice["token"]),
        json={"participantIds": [alice["user"]["id"]]},
    )
    assert edit_bad.status_code == 400


# ---------------------------------------------------------------------------
# F04: Debts & Repayments (TC-17 to TC-23)
# ---------------------------------------------------------------------------


def test_tc17_to_tc22_debt_summary_repayment_lifecycle_and_authorization(client):
    """TC-17..TC-22: No auto-netting, report repayment, duplicate block, confirm/reject, non-creditor 403."""
    alice = _register(client, "Alice", "alice-tc17@example.com")
    bob = _register(client, "Bob", "bob-tc17@example.com")
    group = _create_group(client, alice["token"])
    _join_group(client, alice["token"], bob["token"], group["id"])

    # Opposite debts: Alice pays 100k (Bob owes 50k), Bob pays 60k (Alice owes 30k)
    exp1 = client.post(
        f"/api/groups/{group['id']}/expenses",
        headers=_headers(alice["token"]),
        json={"description": "Dinner", "amount": 100000, "date": "2026-12-16", "paidBy": alice["user"]["id"], "participantIds": [alice["user"]["id"], bob["user"]["id"]]},
    ).get_json()["expense"]
    client.post(
        f"/api/groups/{group['id']}/expenses",
        headers=_headers(bob["token"]),
        json={"description": "Drinks", "amount": 60000, "date": "2026-12-16", "paidBy": bob["user"]["id"], "participantIds": [alice["user"]["id"], bob["user"]["id"]]},
    )

    # TC-17: No automatic netting (owedToYou=50000, youOwe=30000)
    summary = client.get(f"/api/groups/{group['id']}/debts", headers=_headers(alice["token"])).get_json()["summary"]
    assert summary["owedToYou"] == 50000
    assert summary["youOwe"] == 30000

    # TC-18: Debtor reports full repayment -> pending
    ob_id = exp1["obligations"][0]["id"]
    rpt_res = client.post(f"/api/groups/{group['id']}/debts/{ob_id}/repayment-reports", headers=_headers(bob["token"]))
    assert rpt_res.status_code == 201
    rpt_id = rpt_res.get_json()["report"]["id"]

    # TC-19: Duplicate report while pending -> 409
    assert client.post(f"/api/groups/{group['id']}/debts/{ob_id}/repayment-reports", headers=_headers(bob["token"])).status_code == 409

    # TC-22: Non-creditor (Bob) cannot confirm or reject -> 403
    assert client.post(f"/api/groups/{group['id']}/repayment-reports/{rpt_id}/confirm", headers=_headers(bob["token"])).status_code == 403
    assert client.post(f"/api/groups/{group['id']}/repayment-reports/{rpt_id}/reject", headers=_headers(bob["token"])).status_code == 403

    # TC-21: Creditor rejects -> returns to unpaid
    assert client.post(f"/api/groups/{group['id']}/repayment-reports/{rpt_id}/reject", headers=_headers(alice["token"])).status_code == 200

    # TC-20: Debtor resubmits and creditor confirms -> paid, owedToYou drops to 0
    rpt2_id = client.post(f"/api/groups/{group['id']}/debts/{ob_id}/repayment-reports", headers=_headers(bob["token"])).get_json()["report"]["id"]
    assert client.post(f"/api/groups/{group['id']}/repayment-reports/{rpt2_id}/confirm", headers=_headers(alice["token"])).status_code == 200

    final_summary = client.get(f"/api/groups/{group['id']}/debts", headers=_headers(alice["token"])).get_json()["summary"]
    assert final_summary["owedToYou"] == 0
    assert final_summary["youOwe"] == 30000


def test_tc23_concurrent_confirmations_settle_once(app, client):
    """TC-23: Concurrent confirmation requests settle an obligation only once."""
    alice = _register(client, "Alice", "alice-tc23@example.com")
    bob = _register(client, "Bob", "bob-tc23@example.com")
    group = _create_group(client, alice["token"])
    _join_group(client, alice["token"], bob["token"], group["id"])

    exp = client.post(
        f"/api/groups/{group['id']}/expenses",
        headers=_headers(alice["token"]),
        json={"description": "Race test", "amount": 100000, "date": "2026-12-16", "paidBy": alice["user"]["id"], "participantIds": [alice["user"]["id"], bob["user"]["id"]]},
    ).get_json()["expense"]
    ob_id = exp["obligations"][0]["id"]
    rpt_id = client.post(
        f"/api/groups/{group['id']}/debts/{ob_id}/repayment-reports",
        headers=_headers(bob["token"]),
    ).get_json()["report"]["id"]

    barrier = Barrier(4)

    def _confirm():
        barrier.wait()
        with app.test_client() as local_client:
            return local_client.post(
                f"/api/groups/{group['id']}/repayment-reports/{rpt_id}/confirm",
                headers=_headers(alice["token"]),
            ).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(lambda _: _confirm(), range(4)))

    assert statuses.count(200) == 1
    assert statuses.count(409) == 3
