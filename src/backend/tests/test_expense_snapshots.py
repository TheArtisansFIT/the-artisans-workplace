def _record_expense(client, headers, payload):
    response = client.post("/api/groups/grp_test/expenses", headers=headers, json=payload)
    assert response.status_code == 201
    return response.json["expense"]


def test_edit_returns_its_own_obligations(
    client, seeded_app, auth_headers, expense_payload, monkeypatch,
):
    expense = _record_expense(client, auth_headers, expense_payload)
    url = f"/api/groups/grp_test/expenses/{expense['id']}"
    store = seeded_app.extensions["expense_store"]
    update = store.update_expense

    def update_then_interleave(expense_id, changes):
        result = update(expense_id, changes)
        update(expense_id, {"amount": 400})
        return result

    monkeypatch.setattr(store, "update_expense", update_then_interleave)
    response = client.put(url, headers=auth_headers, json={"amount": 200})
    assert response.status_code == 200
    saved = response.json["expense"]
    assert saved["amount"] == 200
    assert saved["obligations"][0]["amount"] == 100
    current = client.get(url, headers=auth_headers).json["expense"]
    assert current["amount"] == 400
    assert current["obligations"][0]["amount"] == 200
    assert current["obligations"][0]["id"] != saved["obligations"][0]["id"]


def test_detail_does_not_mix_pre_report_expense_with_pending_obligation(
    client, seeded_app, auth_headers, other_auth_headers, expense_payload, monkeypatch,
):
    expense = _record_expense(client, auth_headers, expense_payload)
    base = "/api/groups/grp_test"
    url = f"{base}/expenses/{expense['id']}"
    report_url = f"{base}/debts/{expense['obligations'][0]['id']}/repayment-reports"
    store = seeded_app.extensions["expense_store"]
    # Interleave a write after the old standalone read or the new atomic read.
    method = "find_expense_with_obligations" if hasattr(store, "find_expense_with_obligations") else "find_expense"
    read = getattr(store, method)

    def read_then_report(expense_id):
        result = read(expense_id)
        report = seeded_app.test_client().post(report_url, headers=other_auth_headers)
        assert report.status_code == 201
        return result

    with monkeypatch.context() as patch:
        patch.setattr(store, method, read_then_report)
        response = client.get(url, headers=auth_headers)
    assert response.status_code == 200
    before = response.json["expense"]
    assert before["locked"] is False
    assert before["obligations"][0]["status"] == "unpaid"
    after = client.get(url, headers=auth_headers).json["expense"]
    assert after["locked"] is True
    assert after["obligations"][0]["status"] == "pending"
