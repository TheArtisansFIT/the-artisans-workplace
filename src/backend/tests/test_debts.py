from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from pymongo.errors import AutoReconnect


BASE = "/api/groups/grp_test"


def record(client, headers, payload):
    response = client.post(f"{BASE}/expenses", headers=headers, json=payload)
    assert response.status_code == 201
    return response.json["expense"]


def submit(client, headers, expense, group=BASE, **kwargs):
    obligation_id = expense["obligations"][0]["id"]
    return client.post(f"{group}/debts/{obligation_id}/repayment-reports", headers=headers, **kwargs)


def decide(client, headers, report_id, action="confirm", group=BASE):
    return client.post(f"{group}/repayment-reports/{report_id}/{action}", headers=headers)


def test_caller_scope_and_no_netting(client, auth_headers, other_auth_headers, expense_payload,
                                     register_user, seeded_app):
    assert client.get(f"{BASE}/debts").status_code == 401
    assert client.get("/api/groups/missing/debts", headers=auth_headers).status_code == 404
    third = register_user()
    third_headers = {"Authorization": f"Bearer {third['token']}"}
    assert client.get(f"{BASE}/debts", headers=third_headers).status_code == 403
    empty = {"debts": [], "summary": {"youOwe": 0, "owedToYou": 0, "pendingCount": 0}}
    assert client.get(f"{BASE}/debts", headers=auth_headers).json == empty
    record(client, auth_headers, expense_payload)
    record(client, auth_headers, {**expense_payload, "paidBy": "usr_other", "amount": 200000})
    seeded_app.extensions["user_store"].update_user("usr_test", {"bankName": "Example Bank"})
    pending_expense = record(client, auth_headers, expense_payload)
    assert submit(client, other_auth_headers, pending_expense).status_code == 201
    group_store = seeded_app.extensions["group_store"]
    group_store.create_membership({"id": "mem_third", "groupId": "grp_test", "userId": third["user"]["id"],
                                   "role": "Member", "status": "Active", "createdAt": "2026-10-25"})
    assert client.get(f"{BASE}/debts", headers=third_headers).json == empty
    data = client.get(f"{BASE}/debts", headers=auth_headers).json
    assert data["summary"] == {"youOwe": 100000, "owedToYou": 150000, "pendingCount": 1}
    names = {d["debtorId"]: d["debtorName"] for d in data["debts"]}
    names.update({d["creditorId"]: d["creditorName"] for d in data["debts"]})
    assert names == {"usr_test": "Tester", "usr_other": "Other"}
    assert {d["debtorId"] for d in data["debts"]} == {"usr_test", "usr_other"}
    assert all(set(d) == {"id", "groupId", "expenseId", "debtorId", "creditorId", "debtorName",
                          "creditorName", "amount", "status", "createdAt", "latestReport"} for d in data["debts"])
    assert "Example Bank" not in str(data)


@pytest.mark.parametrize("body", ["{}", "null", " ", "{", '{"amount": 1}'])
def test_report_rejects_any_body(client, auth_headers, other_auth_headers, expense_payload, body):
    expense = record(client, auth_headers, expense_payload)
    response = submit(client, other_auth_headers, expense, data=body, content_type="application/json")
    assert response.status_code == 400
    assert response.json["error"]["code"] == "validation_error"
    debt = client.get(f"{BASE}/debts", headers=other_auth_headers).json["debts"][0]
    assert debt["status"] == "unpaid" and debt["latestReport"] is None
    assert client.get(f"{BASE}/expenses/{expense['id']}", headers=auth_headers).json["expense"]["locked"] is False


def test_settlement_and_permanent_lock(client, seeded_app, auth_headers, other_auth_headers, expense_payload):
    expense = record(client, other_auth_headers, expense_payload)
    assert submit(client, auth_headers, expense).status_code == 403
    response = submit(client, other_auth_headers, expense)
    assert response.status_code == 201
    report = response.json["report"]
    assert report["id"].startswith("rpt_")
    assert report["status"] == "pending" and report["decidedAt"] is None
    assert report["amount"] == expense["obligations"][0]["amount"]
    assert response.json["debt"]["latestReport"]["id"] == report["id"]
    pending = client.get(f"{BASE}/debts", headers=other_auth_headers).json
    assert pending["summary"] == {"youOwe": report["amount"], "owedToYou": 0, "pendingCount": 1}
    assert submit(client, other_auth_headers, expense).status_code == 409
    assert decide(client, other_auth_headers, report["id"]).status_code == 403
    expense_url = f"{BASE}/expenses/{expense['id']}"
    assert client.put(expense_url, headers=other_auth_headers, json={"amount": 10}).status_code == 409
    rejected = decide(client, auth_headers, report["id"], "reject")
    assert rejected.status_code == 200
    assert rejected.json["report"]["status"] == "rejected" and rejected.json["report"]["decidedAt"]
    assert rejected.json["debt"]["status"] == "unpaid"
    assert client.delete(expense_url, headers=other_auth_headers).status_code == 409
    assert client.get(f"{BASE}/debts", headers=auth_headers).json["summary"]["owedToYou"] == report["amount"]
    second = submit(client, other_auth_headers, expense).json["report"]
    assert second["id"] != report["id"]
    assert decide(client, auth_headers, report["id"]).status_code == 409
    assert client.get(f"{BASE}/debts", headers=auth_headers).json["debts"][0]["latestReport"]["id"] == second["id"]
    confirmed = decide(client, auth_headers, second["id"])
    assert confirmed.status_code == 200
    assert confirmed.json["report"]["status"] == "confirmed" and confirmed.json["report"]["decidedAt"]
    assert confirmed.json["debt"]["status"] == "paid"
    assert decide(client, auth_headers, second["id"], "reject").status_code == 409
    assert submit(client, other_auth_headers, expense).status_code == 409
    for headers in (auth_headers, other_auth_headers):
        data = client.get(f"{BASE}/debts", headers=headers).json
        assert data["summary"] == {"youOwe": 0, "owedToYou": 0, "pendingCount": 0}
        assert data["debts"][0]["status"] == "paid"
    assert seeded_app.extensions["expense_store"].has_reports_for_expense(expense["id"])


def test_cross_group_ids(client, auth_headers, other_auth_headers, expense_payload):
    expense = record(client, auth_headers, expense_payload)
    response = client.post("/api/groups", headers=other_auth_headers, json={"name": "Other group"})
    other_group = f"/api/groups/{response.json['group']['id']}"
    assert submit(client, other_auth_headers, expense, group=other_group).status_code == 404
    report = submit(client, other_auth_headers, expense).json["report"]
    assert decide(client, other_auth_headers, report["id"], group=other_group).status_code == 404
    assert decide(client, auth_headers, "rpt_missing").status_code == 404


def test_zero_share_is_reportable(client, auth_headers, other_auth_headers, expense_payload):
    expense = record(client, auth_headers, {**expense_payload, "amount": 1, "paidBy": "usr_other"})
    assert expense["obligations"][0]["amount"] == 0
    result = submit(client, auth_headers, expense)
    assert result.status_code == 201 and result.json["report"]["amount"] == 0
    assert decide(client, other_auth_headers, result.json["report"]["id"]).status_code == 200
    assert client.get(f"{BASE}/debts", headers=other_auth_headers).json["summary"]["owedToYou"] == 0


def test_debt_read_failure_is_not_a_zero_balance(client, seeded_app, auth_headers, monkeypatch):
    def unavailable(*args):
        raise AutoReconnect("test read failed")

    monkeypatch.setattr(seeded_app.extensions["expense_store"], "list_debts_for_member", unavailable)
    response = client.get(f"{BASE}/debts", headers=auth_headers)
    assert response.status_code == 503
    assert response.json["error"]["code"] == "database_unavailable"
    assert "summary" not in response.json


def test_memory_races_allow_one_submission_and_one_decision(seeded_app, client, auth_headers,
                                                            other_auth_headers, expense_payload):
    expense = record(client, auth_headers, expense_payload)

    def race(action, count):
        gate = Barrier(count)

        def run(_):
            with seeded_app.test_client() as thread_client:
                gate.wait(timeout=10)
                return action(thread_client)

        with ThreadPoolExecutor(max_workers=count) as pool:
            return list(pool.map(run, range(count)))

    reports = race(lambda c: submit(c, other_auth_headers, expense), 2)
    assert sorted(r.status_code for r in reports) == [201, 409]
    report_id = next(r.json["report"]["id"] for r in reports if r.status_code == 201)
    decisions = race(lambda c: decide(c, auth_headers, report_id), 2)
    assert sorted(r.status_code for r in decisions) == [200, 409]


def test_list_debts_resolves_names_in_a_single_batch(client, auth_headers, expense_payload, seeded_app, monkeypatch):
    record(client, auth_headers, expense_payload)
    record(client, auth_headers, {**expense_payload, "paidBy": "usr_other", "amount": 200000})

    user_store = seeded_app.extensions["user_store"]
    calls = {"find_by_id": 0, "find_by_ids": 0}
    real_find_by_id = user_store.find_by_id
    real_find_by_ids = user_store.find_by_ids

    def counting_find_by_id(user_id):
        calls["find_by_id"] += 1
        return real_find_by_id(user_id)

    def counting_find_by_ids(user_ids):
        calls["find_by_ids"] += 1
        return real_find_by_ids(user_ids)

    monkeypatch.setattr(user_store, "find_by_id", counting_find_by_id)
    monkeypatch.setattr(user_store, "find_by_ids", counting_find_by_ids)

    data = client.get(f"{BASE}/debts", headers=auth_headers).json
    # ``find_by_id`` is only invoked once, by auth to resolve the actor token --
    # never once per debt. All debtor/creditor names come from a single batch call.
    assert calls["find_by_id"] <= 1, "find_by_id must not be called once per debt"
    assert calls["find_by_ids"] == 1, "exactly one batch user lookup is expected"
    assert len(data["debts"]) == 2

    names = {d["debtorId"]: d["debtorName"] for d in data["debts"]}
    names.update({d["creditorId"]: d["creditorName"] for d in data["debts"]})
    assert names == {"usr_test": "Tester", "usr_other": "Other"}


def test_list_debts_name_is_none_for_missing_user(client, auth_headers, expense_payload, seeded_app):
    # A group member that has no user account exercises the missing-user path.
    group_store = seeded_app.extensions["group_store"]
    group_store.create_membership({
        "id": "mem_missing", "groupId": "grp_test", "userId": "usr_missing",
        "role": "Member", "status": "Active", "createdAt": "2026-10-25",
    })
    record(client, auth_headers, {**expense_payload, "participantIds": ["usr_test", "usr_missing"]})

    data = client.get(f"{BASE}/debts", headers=auth_headers).json
    assert len(data["debts"]) == 1
    debt = data["debts"][0]
    assert debt["debtorId"] == "usr_missing"
    assert debt["creditorId"] == "usr_test"
    assert debt["debtorName"] is None
    assert debt["creditorName"] == "Tester"
