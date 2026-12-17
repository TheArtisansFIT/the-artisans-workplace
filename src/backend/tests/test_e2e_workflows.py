"""End-to-end automated workflow tests covering core SplitNest use cases.

Covers multi-step scenarios across:
- UC-09: Record shared expense
- UC-12: View debts and summary
- UC-13: Report repayment
- UC-14: Confirm or reject repayment
"""

BASE = "/api/groups/grp_test"


def test_e2e_expense_to_confirmed_repayment_flow(
    client, auth_headers, other_auth_headers, expense_payload
):
    """Happy path: record expense -> debtor reports repayment -> creditor confirms."""
    create_res = client.post(
        f"{BASE}/expenses", headers=auth_headers, json=expense_payload
    )
    assert create_res.status_code == 201
    expense = create_res.json["expense"]
    obligation_id = expense["obligations"][0]["id"]

    # Debtor submits repayment report (UC-13).
    report_res = client.post(
        f"{BASE}/debts/{obligation_id}/repayment-reports",
        headers=other_auth_headers,
    )
    assert report_res.status_code == 201
    report_id = report_res.json["report"]["id"]

    # Creditor confirms repayment (UC-14).
    confirm_res = client.post(
        f"{BASE}/repayment-reports/{report_id}/confirm",
        headers=auth_headers,
    )
    assert confirm_res.status_code == 200

    # Verify debt is marked paid and expense is now locked.
    debts_res = client.get(f"{BASE}/debts", headers=auth_headers)
    assert debts_res.status_code == 200
    assert debts_res.json["debts"][0]["status"] == "paid"
    assert debts_res.json["summary"]["owedToYou"] == 0

    expense_res = client.get(
        f"{BASE}/expenses/{expense['id']}", headers=auth_headers
    )
    assert expense_res.status_code == 200
    assert expense_res.json["expense"]["locked"] is True


def test_e2e_repayment_rejection_and_resubmission_flow(
    client, auth_headers, other_auth_headers, expense_payload
):
    """Alternate path: report repayment -> creditor rejects -> debtor resubmits -> confirms."""
    create_res = client.post(
        f"{BASE}/expenses", headers=auth_headers, json=expense_payload
    )
    assert create_res.status_code == 201
    obligation_id = create_res.json["expense"]["obligations"][0]["id"]

    # First repayment report is rejected by creditor.
    first_report = client.post(
        f"{BASE}/debts/{obligation_id}/repayment-reports",
        headers=other_auth_headers,
    )
    assert first_report.status_code == 201
    first_report_id = first_report.json["report"]["id"]

    reject_res = client.post(
        f"{BASE}/repayment-reports/{first_report_id}/reject",
        headers=auth_headers,
    )
    assert reject_res.status_code == 200

    # Debt returns to unpaid so debtor can resubmit.
    after_reject = client.get(f"{BASE}/debts", headers=other_auth_headers)
    assert after_reject.json["debts"][0]["status"] == "unpaid"

    second_report = client.post(
        f"{BASE}/debts/{obligation_id}/repayment-reports",
        headers=other_auth_headers,
    )
    assert second_report.status_code == 201
    second_report_id = second_report.json["report"]["id"]

    confirm_res = client.post(
        f"{BASE}/repayment-reports/{second_report_id}/confirm",
        headers=auth_headers,
    )
    assert confirm_res.status_code == 200

    final_debts = client.get(f"{BASE}/debts", headers=other_auth_headers)
    assert final_debts.json["debts"][0]["status"] == "paid"
