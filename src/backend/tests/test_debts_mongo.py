"""Opt-in settlement tests using real MongoDB transactions."""

from concurrent.futures import ThreadPoolExecutor
import os
from threading import Barrier
from uuid import uuid4

import pytest
from pymongo import MongoClient
from pymongo.errors import OperationFailure

from backend.store import MongoExpenseStore
from database.collection import (
    expenses_validator, repayment_obligations_validator, repayment_reports_validator,
)
from database.initialize import initialize_repayment_report_indexes
from test_debts import BASE, decide, record, submit


@pytest.fixture
def mongo_store(seeded_app):
    uri = os.getenv("SPLITNEST_TEST_MONGO_URI")
    if not uri:
        pytest.skip("Set SPLITNEST_TEST_MONGO_URI to run replica-set integration tests")
    with MongoClient(uri, serverSelectionTimeoutMS=5000) as client:
        database = client[f"splitnest_test_{uuid4().hex}"]
        try:
            for name, validator in (
                ("expenses", expenses_validator),
                ("repayment_obligations", repayment_obligations_validator),
                ("repayment_reports", repayment_reports_validator),
            ):
                database.create_collection(name, validator={"$jsonSchema": validator})
            initialize_repayment_report_indexes(database.repayment_reports)
            store = MongoExpenseStore(database)
            seeded_app.extensions["expense_store"] = store
            yield store, database
        finally:
            client.drop_database(database)


def race(app, actions):
    gate = Barrier(len(actions))

    def run(action):
        with app.test_client() as client:
            gate.wait(timeout=15)
            return action(client)

    with ThreadPoolExecutor(max_workers=len(actions)) as pool:
        return list(pool.map(run, actions))


def test_concurrent_submissions_and_twenty_confirmations(
    mongo_store, seeded_app, client, auth_headers, other_auth_headers, expense_payload,
):
    _, database = mongo_store
    expense = record(client, auth_headers, expense_payload)
    submissions = race(seeded_app, [lambda c: submit(c, other_auth_headers, expense)] * 2)
    assert sorted(r.status_code for r in submissions) == [201, 409]
    report_id = next(r.json["report"]["id"] for r in submissions if r.status_code == 201)
    decisions = race(seeded_app, [lambda c: decide(c, auth_headers, report_id)] * 20)
    assert sorted(r.status_code for r in decisions) == [200] + [409] * 19
    assert database.repayment_reports.count_documents({}) == 1
    report = database.repayment_reports.find_one({"_id": report_id})
    assert report["status"] == "Confirmed" and report["decided_at"] >= report["created_at"]
    assert report["expense_id"] == expense["id"]
    assert database.repayment_obligations.find_one()["status"] == "Confirmed"
    assert client.get(f"{BASE}/debts", headers=auth_headers).json["summary"]["owedToYou"] == 0


def test_confirm_races_with_reject(
    mongo_store, seeded_app, client, auth_headers, other_auth_headers, expense_payload,
):
    _, database = mongo_store
    expense = record(client, auth_headers, expense_payload)
    report_id = submit(client, other_auth_headers, expense).json["report"]["id"]
    responses = race(seeded_app, [lambda c: decide(c, auth_headers, report_id, "confirm"),
                                  lambda c: decide(c, auth_headers, report_id, "reject")])
    assert sorted(r.status_code for r in responses) == [200, 409]
    report = database.repayment_reports.find_one()
    obligation = database.repayment_obligations.find_one()
    assert (report["status"], obligation["status"]) in {
        ("Confirmed", "Confirmed"), ("Rejected", "Outstanding"),
    }
    assert database.expenses.find_one()["locked"] is True


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_report_races_with_expense_mutation(
    mongo_store, seeded_app, client, auth_headers, other_auth_headers, expense_payload, method,
):
    _, database = mongo_store
    expense = record(client, auth_headers, expense_payload)
    kwargs = {"json": {"description": "Updated"}} if method == "PUT" else {}
    reporting, mutation = race(seeded_app, [
        lambda c: submit(c, other_auth_headers, expense),
        lambda c: c.open(f"{BASE}/expenses/{expense['id']}", method=method, headers=auth_headers, **kwargs),
    ])
    assert reporting.status_code in {201, 404}
    if reporting.status_code == 201:
        assert mutation.status_code == 409
        assert database.repayment_reports.count_documents({"status": "Pending"}) == 1
        assert database.repayment_obligations.find_one()["status"] == "Pending Confirmation"
    else:
        assert mutation.status_code == (200 if method == "PUT" else 204)
        assert database.repayment_reports.count_documents({}) == 0
        assert not database.repayment_obligations.find_one({"_id": expense["obligations"][0]["id"]})


def test_rollback_after_required_write_fails(
    mongo_store, client, auth_headers, other_auth_headers, expense_payload, monkeypatch,
):
    store, database = mongo_store

    def fail(*args, **kwargs):
        raise OperationFailure("Injected test write failure")

    with monkeypatch.context() as patch:
        patch.setattr(store, "_insert_obligations", fail)
        assert client.post(f"{BASE}/expenses", headers=auth_headers, json=expense_payload).status_code == 503
    assert database.expenses.count_documents({}) == 0
    assert database.repayment_obligations.count_documents({}) == 0
    expense = record(client, auth_headers, expense_payload)
    with monkeypatch.context() as patch:
        patch.setattr(store, "_to_report_document", fail)
        assert submit(client, other_auth_headers, expense).status_code == 503
    assert database.expenses.find_one()["locked"] is False
    assert database.repayment_obligations.find_one()["status"] == "Outstanding"
    assert database.repayment_reports.count_documents({}) == 0
    report_id = submit(client, other_auth_headers, expense).json["report"]["id"]
    with monkeypatch.context() as patch:
        patch.setattr(store, "_transition_obligation", fail)
        assert decide(client, auth_headers, report_id).status_code == 503
    assert database.repayment_reports.find_one()["status"] == "Pending"
    assert database.repayment_obligations.find_one()["status"] == "Pending Confirmation"


def test_same_millisecond_resubmission_and_another_obligation(
    mongo_store, seeded_app, client, auth_headers, other_auth_headers, expense_payload, register_user,
):
    store, database = mongo_store
    third = register_user()["user"]["id"]
    seeded_app.extensions["group_store"].create_membership({
        "id": "mem_third", "groupId": "grp_test", "userId": third,
        "role": "Member", "status": "Active", "createdAt": "2026-10-25",
    })
    expense = record(client, auth_headers, {**expense_payload, "participantIds": ["usr_test", "usr_other", third]})
    obligations = {o["debtorId"]: o["id"] for o in expense["obligations"]}
    now = "2026-10-25T12:00:00.123+00:00"
    documents = database.repayment_reports
    for report_id in ("rpt_z", "rpt_a"):
        store.create_repayment_report("grp_test", "usr_other", obligations["usr_other"],
                                      {"id": report_id, "createdAt": now})
        if report_id == "rpt_z":
            store.decide_repayment_report("grp_test", "usr_test", report_id, "rejected", now)
    assert documents.count_documents({"debtor_id": "usr_other"}) == 2
    assert client.get(f"{BASE}/debts", headers=other_auth_headers).json["debts"][0]["latestReport"]["id"] == "rpt_a"
    store.create_repayment_report("grp_test", third, obligations[third], {"id": "rpt_other", "createdAt": now})
    assert documents.count_documents({"status": "Pending"}) == 2
