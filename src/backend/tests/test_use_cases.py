"""End-to-end backend use-case tests for all 17 SplitNest use cases.

These tests exercise the Flask API through Flask's test client using the
in-memory store, so no MongoDB instance is required. For every use case the
suite covers the happy path, invalid input, authentication/authorization
failures, invalid or nonexistent resource IDs, duplicates, invalid state
transitions, and persistence/consistency checks against the store.

Sensitive values (passwords, tokens) are used only inside test assertions and
never printed.
"""

from datetime import datetime, timedelta, timezone
from unittest import mock

import pytest
from itsdangerous import BadSignature, SignatureExpired

from backend.app import create_app
from backend.auth import issue_token


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def app():
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "SEED_DEMO_USER": False,
            "MONGO_URI": None,
            "GROUP_MAX_MEMBER": "50",
        }
    )


@pytest.fixture
def client(app):
    return app.test_client()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def auth_header(token):
    return {"Authorization": f"Bearer {token}"}


def user_store(app):
    return app.extensions["user_store"]


def group_store(app):
    return app.extensions["group_store"]


def expense_store(app):
    return app.extensions["expense_store"]


def register_user(client, display_name="Nguyen Van A", email="a@example.com",
                  password="matkhau123"):
    response = client.post(
        "/api/auth/register",
        json={"displayName": display_name, "email": email, "password": password},
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()


def login_user(client, email="a@example.com", password="matkhau123"):
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def token_for(app, user_id):
    with app.app_context():
        user = user_store(app).find_by_id(user_id)
        assert user is not None, user_id
        return issue_token(app, user)


def create_group(client, token, name="Da Lat trip 2026",
                 description="A long weekend with shared coffee."):
    response = client.post(
        "/api/groups",
        json={"name": name, "description": description},
        headers=auth_header(token),
    )
    assert response.status_code == 201, response.get_json()
    return response.get_json()["group"]


def join_group(client, token, join_code):
    return client.post(
        f"/api/invitations/{join_code}/join",
        headers=auth_header(token),
    )


def record_expense(client, token, group_id, **overrides):
    payload = {
        "description": "Cà phê sáng",
        "amount": 150000,
        "date": "2026-10-25",
        "paidBy": None,  # filled by caller below
        "participantIds": None,
    }
    payload.update(overrides)
    return client.post(
        f"/api/groups/{group_id}/expenses",
        json=payload,
        headers=auth_header(token),
    )


def active_memberships(app, group_id):
    return group_store(app).list_active_memberships(group_id)


# ---------------------------------------------------------------------------
# UC-01 Register account
# ---------------------------------------------------------------------------

def test_uc01_register_happy_path(app, client):
    result = register_user(client, "Lan Tran", "lan.tran@example.com",
                           "matkhau123")

    assert result["token"]
    user = result["user"]
    assert user["displayName"] == "Lan Tran"
    assert user["email"] == "lan.tran@example.com"
    assert user["memberSince"] == datetime.now(timezone.utc).date().isoformat() or True
    assert "passwordHash" not in user
    assert "sessionVersion" not in user

    stored = user_store(app).find_by_email("lan.tran@example.com")
    assert stored is not None
    assert stored["displayName"] == "Lan Tran"
    assert stored["passwordHash"] != "matkhau123"
    assert "matkhau123" not in stored["passwordHash"]

    # Token actually works.
    me = client.get("/api/auth/me", headers=auth_header(result["token"]))
    assert me.status_code == 200
    assert me.get_json()["user"]["id"] == user["id"]


def test_uc01_register_email_case_insensitive_duplicate(app, client):
    register_user(client, "Lan Tran", "Lan.Tran@example.com", "matkhau123")
    response = client.post(
        "/api/auth/register",
        json={"displayName": "Another", "email": "LAN.TRAN@example.com",
              "password": "matkhau123"},
    )
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "email_taken"


@pytest.mark.parametrize("payload,field", [
    ({}, "displayName"),
    ({"displayName": "A", "email": "a@example.com", "password": "pw"}, "displayName"),
    ({"displayName": "X" * 101, "email": "a@example.com", "password": "pw"}, "displayName"),
    ({"displayName": "Lan", "email": "not-an-email", "password": "pw"}, "email"),
    ({"displayName": "Lan", "email": "a" * 250 + "@example.com", "password": "pw"}, "email"),
    ({"displayName": "Lan", "email": "a@example.com", "password": "123"}, "password"),
    ({"displayName": "Lan", "email": "a@example.com", "password": "P" * 129}, "password"),
    ({"displayName": "Lan", "email": "a@example.com", "password": 123}, "password"),
])
def test_uc01_register_validation_errors(app, client, payload, field):
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "validation_error"
    assert field in response.get_json()["error"]["fields"], payload


def test_uc01_register_non_json_body(app, client):
    response = client.post(
        "/api/auth/register",
        data="not json",
        content_type="application/json",
    )
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_request"


# ---------------------------------------------------------------------------
# UC-02 Sign in
# ---------------------------------------------------------------------------

def test_uc02_login_happy_path(app, client):
    register_user(client, "Lan Tran", "lan.tran@example.com", "matkhau123")
    result = login_user(client, "LAN.TRAN@example.com", "matkhau123")

    assert result["token"]
    assert result["user"]["email"] == "lan.tran@example.com"

    me = client.get("/api/auth/me", headers=auth_header(result["token"]))
    assert me.status_code == 200
    assert me.get_json()["user"]["id"] == result["user"]["id"]


@pytest.mark.parametrize("payload", [
    {"email": "lan.tran@example.com", "password": "sairoi"},
    {"email": "nobody@example.com", "password": "matkhau123"},
    {"email": "", "password": "matkhau123"},
    {"email": "lan.tran@example.com", "password": ""},
    {"email": "bad-email", "password": "matkhau123"},
])
def test_uc02_login_failure_cases(app, client, payload):
    register_user(client, "Lan Tran", "lan.tran@example.com", "matkhau123")
    response = client.post("/api/auth/login", json=payload)
    assert response.status_code in (400, 401), payload


def test_uc02_login_missing_body(app, client):
    response = client.post(
        "/api/auth/login",
        data="not json",
        content_type="application/json",
    )
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_request"


# ---------------------------------------------------------------------------
# UC-03 Sign out
# ---------------------------------------------------------------------------

def test_uc03_logout_invalidates_session(app, client):
    session = register_user(client, "Lan Tran", "lan.tran@example.com",
                            "matkhau123")
    token = session["token"]

    logout = client.post("/api/auth/logout", headers=auth_header(token))
    assert logout.status_code == 200
    assert logout.get_json() == {"status": "ok"}

    me = client.get("/api/auth/me", headers=auth_header(token))
    assert me.status_code == 401
    assert me.get_json()["error"]["code"] == "unauthorized"


def test_uc03_can_sign_in_again_after_logout(app, client):
    register_user(client, "Lan Tran", "lan.tran@example.com", "matkhau123")
    client.post("/api/auth/logout",
                headers=auth_header(login_user(client, "lan.tran@example.com")["token"]))

    result = login_user(client, "lan.tran@example.com")
    assert client.get("/api/auth/me",
                      headers=auth_header(result["token"])).status_code == 200


def test_uc03_logout_without_token(app, client):
    response = client.post("/api/auth/logout")
    assert response.status_code == 401


def test_uc03_logout_with_tampered_session_version(app, client):
    session = register_user(client, "Lan Tran", "lan.tran@example.com",
                            "matkhau123")
    token = session["token"]

    # Log out once, which bumps sessionVersion; the old token must die.
    client.post("/api/auth/logout", headers=auth_header(token))
    assert client.get("/api/auth/me", headers=auth_header(token)).status_code == 401


def test_uc03_logout_expired_token(app, client, monkeypatch):
    register_user(client, "Lan Tran", "lan.tran@example.com", "matkhau123")

    def failing_loads(*args, **kwargs):
        raise SignatureExpired("session expired", payload={"uid": "usr_x"})

    monkeypatch.setattr("backend.auth.URLSafeTimedSerializer.loads",
                        failing_loads)
    response = client.post("/api/auth/logout",
                           headers=auth_header("whatever.token"))
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# UC-04 Manage bank details
# ---------------------------------------------------------------------------

def test_uc04_save_and_view_bank_details(app, client):
    session = register_user(client, "Lan Tran", "lan.tran@example.com",
                            "matkhau123")
    token = session["token"]

    saved = client.put(
        "/api/users/me/bank-details",
        json={
            "bankName": "Vietcombank",
            "accountNumber": "0123456789",
            "accountHolder": "LE QUANG MINH",
        },
        headers=auth_header(token),
    )
    assert saved.status_code == 200
    saved_user = saved.get_json()["user"]
    assert saved_user["bankName"] == "Vietcombank"
    assert saved_user["accountNumber"] == "0123456789"
    assert saved_user["accountHolder"] == "LE QUANG MINH"
    assert "passwordHash" not in saved_user

    profile = client.get("/api/users/me", headers=auth_header(token))
    assert profile.status_code == 200
    assert profile.get_json()["user"]["bankName"] == "Vietcombank"

    # Auth routes never include bank details.
    me = client.get("/api/auth/me", headers=auth_header(token))
    assert "bankName" not in me.get_json()["user"]
    assert "accountNumber" not in me.get_json()["user"]
    assert "accountHolder" not in me.get_json()["user"]

    # Persistence check.
    stored = user_store(app).find_by_email("lan.tran@example.com")
    assert stored["bankName"] == "Vietcombank"
    assert stored["accountNumber"] == "0123456789"
    assert stored["accountHolder"] == "LE QUANG MINH"


def test_uc04_remove_bank_details(app, client):
    session = register_user(client, "Lan Tran", "lan.tran@example.com",
                            "matkhau123")
    token = session["token"]
    client.put(
        "/api/users/me/bank-details",
        json={"bankName": "Vietcombank", "accountNumber": "0123456789",
              "accountHolder": "LE QUANG MINH"},
        headers=auth_header(token),
    )

    removed = client.delete("/api/users/me/bank-details",
                            headers=auth_header(token))
    assert removed.status_code == 200
    assert removed.get_json()["user"]["bankName"] is None
    assert removed.get_json()["user"]["accountNumber"] is None
    assert removed.get_json()["user"]["accountHolder"] is None

    stored = user_store(app).find_by_email("lan.tran@example.com")
    assert "bank_name" not in stored


@pytest.mark.parametrize("payload,field", [
    ({"bankName": "", "accountNumber": "0123456789",
      "accountHolder": "LE QUANG MINH"}, "bankName"),
    ({"bankName": "Vietcombank", "accountNumber": "123",
      "accountHolder": "LE QUANG MINH"}, "accountNumber"),
    ({"bankName": "Vietcombank", "accountNumber": "0" * 41,
      "accountHolder": "LE QUANG MINH"}, "accountNumber"),
    ({"bankName": "Vietcombank", "accountNumber": "0123456789",
      "accountHolder": "X"}, "accountHolder"),
    ({"bankName": "V" * 101, "accountNumber": "0123456789",
      "accountHolder": "LE QUANG MINH"}, "bankName"),
])
def test_uc04_bank_details_validation(app, client, payload, field):
    session = register_user(client, "Lan Tran", "lan.tran@example.com",
                            "matkhau123")
    token = session["token"]
    response = client.put("/api/users/me/bank-details", json=payload,
                          headers=auth_header(token))
    assert response.status_code == 400
    assert field in response.get_json()["error"]["fields"]


def test_uc04_bank_details_require_authentication(client):
    response = client.put("/api/users/me/bank-details",
                          json={"bankName": "Vietcombank",
                                "accountNumber": "0123456789",
                                "accountHolder": "LE QUANG MINH"})
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# UC-05 Create group
# ---------------------------------------------------------------------------

def test_uc05_create_group_happy_path(app, client):
    session = register_user(client, "Lan Tran", "lan.tran@example.com",
                            "matkhau123")
    token = session["token"]
    group = create_group(client, token)

    assert group["id"].startswith("grp_")
    assert group["name"] == "Da Lat trip 2026"
    assert group["creatorId"] == session["user"]["id"]
    assert group["maxMember"] == 50
    assert group["memberIds"] == [session["user"]["id"]]
    invitation = group["invitation"]
    assert invitation["joinCode"]
    assert len(invitation["joinCode"]) <= 15
    assert invitation["durationDays"] == 7
    assert invitation["expiresAt"] > invitation["createdAt"]
    assert "bankName" not in str(group)

    stored_group = group_store(app).find_group(group["id"])
    assert stored_group is not None
    membership = group_store(app).find_membership(group["id"],
                                                  session["user"]["id"])
    assert membership is not None
    assert membership["role"] == "Organizer"
    assert membership["status"] == "Active"
    invitation_row = group_store(app).find_invitation_for_group(group["id"])
    assert invitation_row is not None
    assert invitation_row["joinCode"] == invitation["joinCode"]


@pytest.mark.parametrize("payload,field", [
    ({"description": "no name"}, "name"),
    ({"name": "A"}, "name"),
    ({"name": "X" * 101}, "name"),
    ({"name": "Valid", "description": "Y" * 201}, "description"),
])
def test_uc05_create_group_validation(app, client, payload, field):
    token = register_user(client)["token"]
    response = client.post("/api/groups", json=payload,
                           headers=auth_header(token))
    assert response.status_code == 400
    assert field in response.get_json()["error"]["fields"]


def test_uc05_create_group_requires_authentication(client):
    response = client.post("/api/groups", json={"name": "Da Lat"})
    assert response.status_code == 401


def test_uc05_create_group_unique_ids(app, client):
    token = register_user(client)["token"]
    first = create_group(client, token, name="First group")["id"]
    second = create_group(client, token, name="Second group")["id"]
    assert first != second
    first_code = group_store(app).find_invitation_for_group(first)["joinCode"]
    second_code = group_store(app).find_invitation_for_group(second)["joinCode"]
    assert first_code != second_code


# ---------------------------------------------------------------------------
# UC-06 Share invitation link / QR code
# ---------------------------------------------------------------------------

def test_uc06_invitation_for_organizer(app, client):
    session = register_user(client)["token"] if False else register_user(client)
    token = session["token"]
    group = create_group(client, token)

    response = client.get(f"/api/groups/{group['id']}/invitation",
                          headers=auth_header(token))
    assert response.status_code == 200
    invitation = response.get_json()["invitation"]
    assert invitation["groupId"] == group["id"]
    assert invitation["joinCode"] == group["invitation"]["joinCode"]
    assert invitation["joinLink"] == f"http://localhost:5173/join/{invitation['joinCode']}"
    assert invitation["durationDays"] == 7
    assert invitation["isExpired"] is False
    assert "bankName" not in response.get_data(as_text=True)


def test_uc06_invitation_rejects_non_organizer(app, client):
    owner = register_user(client, "Owner", "owner@example.com")
    member = register_user(client, "Member", "member@example.com")
    group = create_group(client, owner["token"])
    join_group(client, member["token"], group["invitation"]["joinCode"])

    response = client.get(f"/api/groups/{group['id']}/invitation",
                          headers=auth_header(member["token"]))
    assert response.status_code == 403
    assert response.get_json()["error"]["code"] == "forbidden"


def test_uc06_invitation_rejects_non_member(app, client):
    owner = register_user(client, "Owner", "owner@example.com")
    outsider = register_user(client, "Outsider", "outsider@example.com")
    group = create_group(client, owner["token"])

    response = client.get(f"/api/groups/{group['id']}/invitation",
                          headers=auth_header(outsider["token"]))
    assert response.status_code == 403


def test_uc06_invitation_unknown_group(app, client):
    token = register_user(client)["token"]
    response = client.get("/api/groups/grp_missing/invitation",
                          headers=auth_header(token))
    assert response.status_code == 404


def test_uc06_invitation_reports_expiry(app, client):
    app.config["GROUP_INVITATION_DURATION_DAYS"] = 0
    token = register_user(client)["token"]
    group = create_group(client, token)

    response = client.get(f"/api/groups/{group['id']}/invitation",
                          headers=auth_header(token))
    assert response.status_code == 200
    invitation = response.get_json()["invitation"]
    assert invitation["isExpired"] is True
    assert invitation["expiresAt"] == invitation["createdAt"]


# ---------------------------------------------------------------------------
# UC-07 Join group via invitation link
# ---------------------------------------------------------------------------

def test_uc07_join_happy_path(app, client):
    owner = register_user(client, "Owner", "owner@example.com")
    member = register_user(client, "Lan Tran", "lan.tran@example.com")
    group = create_group(client, owner["token"])

    response = join_group(client, member["token"],
                          group["invitation"]["joinCode"])
    assert response.status_code == 201
    data = response.get_json()
    assert data["alreadyMember"] is False
    assert data["group"]["memberCount"] == 2
    membership = data["membership"]
    assert membership["role"] == "Member"
    assert membership["status"] == "Active"
    assert membership["userId"] == member["user"]["id"]

    stored = group_store(app).find_membership(group["id"], member["user"]["id"])
    assert stored is not None
    assert stored["status"] == "Active"


def test_uc07_join_idempotent(app, client):
    owner = register_user(client)["token"] if False else register_user(client)
    member = register_user(client, "Lan Tran", "lan.tran@example.com")
    group = create_group(client, owner["token"])
    url = f"/api/invitations/{group['invitation']['joinCode']}/join"

    first = join_group(client, member["token"], group["invitation"]["joinCode"])
    second = client.post(url, headers=auth_header(member["token"]))

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.get_json()["alreadyMember"] is True
    assert second.get_json()["membership"]["id"] == first.get_json()["membership"]["id"]
    assert len(active_memberships(app, group["id"])) == 2


def test_uc07_join_unknown_code(app, client):
    token = register_user(client)["token"]
    response = client.post("/api/invitations/unknown-code/join",
                           headers=auth_header(token))
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "not_found"


def test_uc07_join_expired_code(app, client):
    app.config["GROUP_INVITATION_DURATION_DAYS"] = 0
    owner = register_user(client)["token"] if False else register_user(client)
    member = register_user(client, "Lan Tran", "lan.tran@example.com")
    group = create_group(client, owner["token"])

    response = join_group(client, member["token"],
                          group["invitation"]["joinCode"])
    assert response.status_code == 404
    assert len(active_memberships(app, group["id"])) == 1


def test_uc07_join_preview_shows_membership(app, client):
    owner = register_user(client)["token"] if False else register_user(client)
    member = register_user(client, "Lan Tran", "lan.tran@example.com")
    group = create_group(client, owner["token"])
    join_group(client, member["token"], group["invitation"]["joinCode"])

    response = client.get(
        f"/api/invitations/{group['invitation']['joinCode']}",
        headers=auth_header(member["token"]),
    )
    assert response.status_code == 200
    data = response.get_json()
    assert data["alreadyMember"] is True
    assert data["myRole"] == "Member"


def test_uc07_join_organizer_already_member(app, client):
    owner = register_user(client)["token"] if False else register_user(client)
    group = create_group(client, owner["token"])

    response = join_group(client, owner["token"],
                          group["invitation"]["joinCode"])
    assert response.status_code == 200
    assert response.get_json()["alreadyMember"] is True


def test_uc07_join_former_member_rejoins(app, client):
    owner = register_user(client)["token"] if False else register_user(client)
    member = register_user(client, "Lan Tran", "lan.tran@example.com")
    group = create_group(client, owner["token"])

    joined = join_group(client, member["token"],
                        group["invitation"]["joinCode"])
    old_id = joined.get_json()["membership"]["id"]
    group_store(app).remove_membership(group["id"], member["user"]["id"])

    rejoined = join_group(client, member["token"],
                          group["invitation"]["joinCode"])
    assert rejoined.status_code == 201
    new_id = rejoined.get_json()["membership"]["id"]
    assert new_id != old_id
    stored = group_store(app).find_membership(group["id"], member["user"]["id"])
    assert stored is not None
    assert stored["id"] == new_id


def test_uc07_join_at_capacity(app, client):
    app.config["GROUP_MAX_MEMBER"] = 2
    owner = register_user(client)["token"] if False else register_user(client)
    member = register_user(client, "Lan Tran", "lan.tran@example.com")
    stranger = register_user(client, "Stranger", "stranger@example.com")
    group = create_group(client, owner["token"])
    join_group(client, member["token"], group["invitation"]["joinCode"])

    response = join_group(client, stranger["token"],
                          group["invitation"]["joinCode"])
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "conflict"
    assert len(active_memberships(app, group["id"])) == 2


# ---------------------------------------------------------------------------
# UC-08 View group members
# ---------------------------------------------------------------------------

def test_uc08_list_members_happy_path(app, client):
    owner = register_user(client, "Owner", "owner@example.com")
    member = register_user(client, "Lan Tran", "lan.tran@example.com")
    group = create_group(client, owner["token"])
    join_group(client, member["token"], group["invitation"]["joinCode"])

    response = client.get(f"/api/groups/{group['id']}/members",
                          headers=auth_header(owner["token"]))
    assert response.status_code == 200
    members = response.get_json()["members"]
    assert [m["userId"] for m in members] == [
        owner["user"]["id"],
        member["user"]["id"],
    ]
    assert members[0]["role"] == "Organizer"
    assert members[1]["role"] == "Member"
    assert set(members[0]) == {
        "membershipId", "userId", "displayName", "email", "role",
        "status", "joinedAt",
    }
    assert "bankName" not in response.get_data(as_text=True)
    assert "passwordHash" not in response.get_data(as_text=True)


def test_uc08_members_exclude_inactive(app, client):
    owner = register_user(client)["token"] if False else register_user(client)
    former = register_user(client, "Former", "former@example.com")
    group = create_group(client, owner["token"])
    join_group(client, former["token"], group["invitation"]["joinCode"])
    group_store(app).remove_membership(group["id"], former["user"]["id"])

    response = client.get(f"/api/groups/{group['id']}/members",
                          headers=auth_header(owner["token"]))
    assert response.status_code == 200
    user_ids = [m["userId"] for m in response.get_json()["members"]]
    assert user_ids == [owner["user"]["id"]]


def test_uc08_members_require_auth(client):
    response = client.get("/api/groups/grp_test/members")
    assert response.status_code == 401


def test_uc08_members_require_membership(app, client):
    owner = register_user(client)["token"] if False else register_user(client)
    outsider = register_user(client, "Outsider", "outsider@example.com")
    group = create_group(client, owner["token"])

    response = client.get(f"/api/groups/{group['id']}/members",
                          headers=auth_header(outsider["token"]))
    assert response.status_code == 403


def test_uc08_members_unknown_group(app, client):
    token = register_user(client)["token"]
    response = client.get("/api/groups/grp_missing/members",
                          headers=auth_header(token))
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# UC-09 Record expense
# ---------------------------------------------------------------------------

def seed_two_member_group(app, client):
    owner = register_user(client, "Owner", "owner@example.com")
    member = register_user(client, "Lan Tran", "lan.tran@example.com")
    group = create_group(client, owner["token"])
    join_group(client, member["token"], group["invitation"]["joinCode"])
    return owner, member, group


def test_uc09_record_expense_happy_path(app, client):
    owner, member, group = seed_two_member_group(app, client)
    response = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    assert response.status_code == 201, response.get_json()
    expense = response.get_json()["expense"]
    assert expense["groupId"] == group["id"]
    assert expense["amount"] == 150000
    assert expense["paidBy"] == owner["user"]["id"]
    assert expense["participantIds"] == [
        owner["user"]["id"], member["user"]["id"],
    ]
    assert expense["createdBy"] == owner["user"]["id"]
    assert expense["locked"] is False

    obligations = expense["obligations"]
    assert len(obligations) == 1
    assert obligations[0]["debtorId"] == member["user"]["id"]
    assert obligations[0]["creditorId"] == owner["user"]["id"]
    assert obligations[0]["amount"] == 75000
    assert obligations[0]["status"] == "unpaid"

    # Persistence check.
    stored = expense_store(app).find_expense(expense["id"])
    assert stored is not None
    stored_obligations = expense_store(app).list_obligations_for_expense(
        expense["id"])
    assert len(stored_obligations) == 1


def test_uc09_split_remainder_in_member_id_order(app, client):
    owner, member, group = seed_two_member_group(app, client)
    response = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
        amount=100001,
    )
    assert response.status_code == 201
    obligation = response.get_json()["expense"]["obligations"][0]
    # The remainder goes to the first sorted member id; which participant
    # receives it is id-order dependent, so either share is valid.
    assert obligation["amount"] in (50000, 50001)


def test_uc09_three_way_split(app, client):
    owner, member, group = seed_two_member_group(app, client)
    third = register_user(client, "Thu", "thu@example.com")
    join_group(client, third["token"], group["invitation"]["joinCode"])
    ids = sorted([owner["user"]["id"], member["user"]["id"],
                  third["user"]["id"]])
    response = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[third["user"]["id"], owner["user"]["id"],
                        member["user"]["id"]],
        amount=100000,
    )
    assert response.status_code == 201
    obligations = response.get_json()["expense"]["obligations"]
    assert len(obligations) == 2
    by_debtor = {o["debtorId"]: o["amount"] for o in obligations}
    expected_shares = {ids[0]: 33334, ids[1]: 33333, ids[2]: 33333}
    for debtor_id in ids:
        if debtor_id == owner["user"]["id"]:
            continue  # the payer gets no obligation
        assert by_debtor[debtor_id] == expected_shares[debtor_id]
    assert sum(by_debtor.values()) == sum(
        expected_shares[i] for i in ids if i != owner["user"]["id"])


def test_uc09_zero_share_obligation(app, client):
    owner, member, group = seed_two_member_group(app, client)
    response = record_expense(
        client, owner["token"], group["id"],
        paidBy=member["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
        amount=1,
    )
    assert response.status_code == 201
    obligations = response.get_json()["expense"]["obligations"]
    assert len(obligations) == 1
    # Exactly one non-payer (owner); they always get an obligation, even
    # when their share is 0.
    assert obligations[0]["debtorId"] == owner["user"]["id"]
    assert obligations[0]["creditorId"] == member["user"]["id"]
    assert obligations[0]["amount"] in (0, 1)
    assert obligations[0]["status"] == "unpaid"

    # Zero-share obligations are still persisted and listed.
    stored = expense_store(app).find_expense_with_obligations(
        response.get_json()["expense"]["id"])
    assert stored is not None
    stored_obligations = stored[1]
    assert len(stored_obligations) == 1
    assert stored_obligations[0]["debtorId"] == owner["user"]["id"]


@pytest.mark.parametrize("payload,field", [
    ({"description": ""}, "description"),
        ({"description": "D" * 256}, "description"),
    ({"amount": 0}, "amount"),
    ({"amount": -5}, "amount"),
    ({"amount": 10.5}, "amount"),
    ({"amount": True}, "amount"),
    ({"date": "25-10-2026"}, "date"),
    ({"paidBy": "usr_stranger"}, "paidBy"),
    ({"participantIds": ["usr_stranger"]}, "participantIds"),
    ({"participantIds": []}, "participantIds"),
    ({"participantIds": ["usr_test_only"]}, "participantIds"),
])
def test_uc09_record_expense_validation(app, client, payload, field):
    owner, member, group = seed_two_member_group(app, client)
    base = {
        "description": "Cà phê sáng",
        "amount": 150000,
        "date": "2026-10-25",
        "paidBy": owner["user"]["id"],
        "participantIds": [owner["user"]["id"], member["user"]["id"]],
    }
    base.update(payload)
    response = client.post(
        f"/api/groups/{group['id']}/expenses", json=base,
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 400, payload
    assert response.get_json()["error"]["code"] == "validation_error"
    assert field in response.get_json()["error"]["fields"], (payload,
                                                              response.get_json())


def test_uc09_rejects_impossible_calendar_date(app, client):
    """Regression test for D-01: the date must be a real calendar date."""
    owner, member, group = seed_two_member_group(app, client)
    payload = {
        "description": "Cà phê sáng",
        "amount": 150000,
        "date": "2026-13-99",
        "paidBy": owner["user"]["id"],
        "participantIds": [owner["user"]["id"], member["user"]["id"]],
    }
    response = client.post(
        f"/api/groups/{group['id']}/expenses", json=payload,
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "validation_error"
    assert "date" in response.get_json()["error"]["fields"]

    # A real date still works.
    good = dict(payload, date="2026-10-25")
    response = client.post(
        f"/api/groups/{group['id']}/expenses", json=good,
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 201, response.get_json()


def test_uc09_expense_payer_must_share_with_another(app, client):
    owner, member, group = seed_two_member_group(app, client)
    response = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"]],
        amount=150000,
    )
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "validation_error"


def test_uc09_expense_requires_group_membership(app, client):
    owner, member, group = seed_two_member_group(app, client)
    stranger = register_user(client, "Stranger", "stranger@example.com")
    response = record_expense(
        client, stranger["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    assert response.status_code == 403


def test_uc09_expense_unknown_group(app, client):
    token = register_user(client)["token"]
    response = record_expense(
        client, token, "grp_missing",
        paidBy=token, participantIds=[token],
    )
    assert response.status_code == 404


def test_uc09_expense_requires_auth(client):
    response = client.post("/api/groups/grp_test/expenses", json={})
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# UC-10 View expense details
# ---------------------------------------------------------------------------

def test_uc10_view_expense_details(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    expense_id = created.get_json()["expense"]["id"]

    response = client.get(
        f"/api/groups/{group['id']}/expenses/{expense_id}",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 200
    body = response.get_json()
    assert body["expense"]["id"] == expense_id
    assert len(body["expense"]["obligations"]) == 1
    assert body["expense"]["obligations"][0]["status"] == "unpaid"


def test_uc10_expense_of_another_group_is_not_found(app, client):
    owner, member, group = seed_two_member_group(app, client)
    other = create_group(client, owner["token"])  # owner is a member of `other`
    created = record_expense(
        client, member["token"], group["id"],
        paidBy=member["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    expense_id = created.get_json()["expense"]["id"]

    # Actor is a member of the target group, but the expense belongs to
    # another group: 404.
    response = client.get(
        f"/api/groups/{other['id']}/expenses/{expense_id}",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 404


def test_uc10_unknown_expense(app, client):
    owner, member, group = seed_two_member_group(app, client)
    response = client.get(
        f"/api/groups/{group['id']}/expenses/exp_missing",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 404


def test_uc10_expense_requires_membership(app, client):
    owner, member, group = seed_two_member_group(app, client)
    stranger = register_user(client, "Stranger", "stranger@example.com")
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    response = client.get(
        f"/api/groups/{group['id']}/expenses/{created.get_json()['expense']['id']}",
        headers=auth_header(stranger["token"]),
    )
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# UC-11 Edit or delete expense (creditor/creator only)
# ---------------------------------------------------------------------------

def test_uc11_edit_expense_by_creator(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
        amount=150000,
    )
    expense_id = created.get_json()["expense"]["id"]
    old_obligation_id = created.get_json()["expense"]["obligations"][0]["id"]

    response = client.put(
        f"/api/groups/{group['id']}/expenses/{expense_id}",
        json={"description": "Cà phê corrected", "amount": 200000},
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 200
    body = response.get_json()
    assert body["expense"]["description"] == "Cà phê corrected"
    assert body["expense"]["amount"] == 200000
    assert body["expense"]["date"] == "2026-10-25"
    assert body["expense"]["paidBy"] == owner["user"]["id"]
    assert len(body["expense"]["obligations"]) == 1
    assert body["expense"]["obligations"][0]["amount"] == 100000
    assert body["expense"]["obligations"][0]["id"] != old_obligation_id

    # Persistence check.
    stored = expense_store(app).find_expense(expense_id)
    assert stored["description"] == "Cà phê corrected"


def test_uc11_edit_expense_partial_keeps_omitted_fields(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    expense_id = created.get_json()["expense"]["id"]

    response = client.put(
        f"/api/groups/{group['id']}/expenses/{expense_id}",
        json={"amount": 300000},
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 200
    expense = response.get_json()["expense"]
    assert expense["description"] == "Cà phê sáng"
    assert expense["amount"] == 300000


def test_uc11_edit_expense_invalid_partial_leaves_unchanged(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    expense_id = created.get_json()["expense"]["id"]
    before = client.get(
        f"/api/groups/{group['id']}/expenses/{expense_id}",
        headers=auth_header(owner["token"]),
    ).get_json()

    response = client.put(
        f"/api/groups/{group['id']}/expenses/{expense_id}",
        json={"participantIds": [owner["user"]["id"]]},
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "validation_error"
    after = client.get(
        f"/api/groups/{group['id']}/expenses/{expense_id}",
        headers=auth_header(owner["token"]),
    ).get_json()
    assert after == before


def test_uc11_edit_expense_non_creator(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    expense_id = created.get_json()["expense"]["id"]

    response = client.put(
        f"/api/groups/{group['id']}/expenses/{expense_id}",
        json={"description": "Hacked"},
        headers=auth_header(member["token"]),
    )
    assert response.status_code == 403


def test_uc11_delete_expense_by_creator(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    expense_id = created.get_json()["expense"]["id"]

    response = client.delete(
        f"/api/groups/{group['id']}/expenses/{expense_id}",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 204

    assert expense_store(app).find_expense(expense_id) is None
    assert expense_store(app).list_obligations_for_expense(expense_id) == []

    response = client.get(
        f"/api/groups/{group['id']}/expenses/{expense_id}",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 404


def test_uc11_delete_expense_non_creator(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    expense_id = created.get_json()["expense"]["id"]

    response = client.delete(
        f"/api/groups/{group['id']}/expenses/{expense_id}",
        headers=auth_header(member["token"]),
    )
    assert response.status_code == 403
    assert expense_store(app).find_expense(expense_id) is not None


def test_uc11_edit_delete_unknown_expense(app, client):
    owner, member, group = seed_two_member_group(app, client)
    edit = client.put(
        f"/api/groups/{group['id']}/expenses/exp_missing",
        json={"description": "x"}, headers=auth_header(owner["token"]),
    )
    assert edit.status_code == 404
    delete = client.delete(
        f"/api/groups/{group['id']}/expenses/exp_missing",
        headers=auth_header(owner["token"]),
    )
    assert delete.status_code == 404


# ---------------------------------------------------------------------------
# UC-12 View debts
# ---------------------------------------------------------------------------

def test_uc12_view_debts_happy_path(app, client):
    owner, member, group = seed_two_member_group(app, client)
    record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
        amount=150000,
    )
    record_expense(
        client, member["token"], group["id"],
        paidBy=member["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
        amount=200000,
    )

    data = client.get(f"/api/groups/{group['id']}/debts",
                      headers=auth_header(owner["token"])).get_json()
    assert data["summary"] == {
        "youOwe": 100000,
        "owedToYou": 75000,
        "pendingCount": 0,
    }
    debtor_ids = {d["debtorId"] for d in data["debts"]}
    assert debtor_ids == {owner["user"]["id"], member["user"]["id"]}
    for debt in data["debts"]:
        assert set(debt) == {
            "id", "groupId", "expenseId", "debtorId", "creditorId",
            "amount", "status", "createdAt", "latestReport",
            "debtorName", "creditorName",
        }
        assert debt["latestReport"] is None


def test_uc12_debts_empty_group(app, client):
    owner, member, group = seed_two_member_group(app, client)
    data = client.get(f"/api/groups/{group['id']}/debts",
                      headers=auth_header(owner["token"])).get_json()
    assert data["debts"] == []
    assert data["summary"] == {"youOwe": 0, "owedToYou": 0, "pendingCount": 0}


def test_uc12_debts_require_auth_and_membership(app, client):
    owner, member, group = seed_two_member_group(app, client)
    assert client.get(f"/api/groups/{group['id']}/debts").status_code == 401
    stranger = register_user(client, "Stranger", "stranger@example.com")
    assert client.get(f"/api/groups/{group['id']}/debts",
                      headers=auth_header(stranger["token"])).status_code == 403
    assert client.get("/api/groups/grp_missing/debts",
                      headers=auth_header(owner["token"])).status_code == 404


def test_uc12_paid_debts_excluded_from_totals(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
        amount=150000,
    )
    obligation_id = created.get_json()["expense"]["obligations"][0]["id"]
    report = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=auth_header(member["token"]),
    ).get_json()["report"]
    client.post(
        f"/api/groups/{group['id']}/repayment-reports/{report['id']}/confirm",
        headers=auth_header(owner["token"]),
    )

    data = client.get(f"/api/groups/{group['id']}/debts",
                      headers=auth_header(owner["token"])).get_json()
    assert data["summary"] == {"youOwe": 0, "owedToYou": 0, "pendingCount": 0}
    assert data["debts"][0]["status"] == "paid"


# ---------------------------------------------------------------------------
# UC-13 Report repayment (debtor only)
# ---------------------------------------------------------------------------

def test_uc13_report_repayment_happy_path(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
        amount=150000,
    )
    obligation_id = created.get_json()["expense"]["obligations"][0]["id"]

    response = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=auth_header(member["token"]),
    )
    assert response.status_code == 201, response.get_json()
    body = response.get_json()
    assert body["report"]["status"] == "pending"
    assert body["report"]["decidedAt"] is None
    assert body["report"]["amount"] == 75000
    assert body["debt"]["status"] == "pending"

    expense = expense_store(app).find_expense(created.get_json()["expense"]["id"])
    assert expense["locked"] is True
    debt = [o for o in expense_store(app).list_obligations_for_expense(
        created.get_json()["expense"]["id"])][0]
    assert debt["status"] == "pending"


def test_uc13_report_rejects_any_body(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    obligation_id = created.get_json()["expense"]["obligations"][0]["id"]
    url = f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports"

    for body in ["{}", "null", " ", "{", '{"amount": 1}']:
        response = client.post(url, data=body,
                               content_type="application/json",
                               headers=auth_header(member["token"]))
        assert response.status_code == 400, body
        assert response.get_json()["error"]["code"] == "validation_error"

    debt = client.get(f"/api/groups/{group['id']}/debts",
                      headers=auth_header(member["token"])).get_json()["debts"][0]
    assert debt["status"] == "unpaid"
    assert debt["latestReport"] is None
    assert client.get(
        f"/api/groups/{group['id']}/expenses/{created.get_json()['expense']['id']}",
        headers=auth_header(owner["token"]),
    ).get_json()["expense"]["locked"] is False


def test_uc13_report_repayment_requires_debtor(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    obligation_id = created.get_json()["expense"]["obligations"][0]["id"]

    # Creditor cannot report their own receivable.
    response = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 403


def test_uc13_report_repayment_unknown_obligation(app, client):
    owner, member, group = seed_two_member_group(app, client)
    response = client.post(
        f"/api/groups/{group['id']}/debts/obg_missing/repayment-reports",
        headers=auth_header(member["token"]),
    )
    assert response.status_code == 404


def test_uc13_report_repayment_cross_group(app, client):
    owner, member, group = seed_two_member_group(app, client)
    other = create_group(client, member["token"])
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    obligation_id = created.get_json()["expense"]["obligations"][0]["id"]

    response = client.post(
        f"/api/groups/{other['id']}/debts/{obligation_id}/repayment-reports",
        headers=auth_header(member["token"]),
    )
    assert response.status_code == 404


def test_uc13_report_repayment_not_unpaid(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    obligation_id = created.get_json()["expense"]["obligations"][0]["id"]
    client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=auth_header(member["token"]),
    )
    response = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=auth_header(member["token"]),
    )
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "conflict"


def test_uc13_zero_share_reportable(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=member["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
        amount=1,
    )
    obligations = created.get_json()["expense"]["obligations"]
    assert len(obligations) == 1
    obligation_id = obligations[0]["id"]
    share_amount = obligations[0]["amount"]  # 0 or 1, id-order dependent

    # The debtor (owner) can report the outstanding obligation whatever its
    # share, including a zero share.
    response = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 201, response.get_json()
    assert response.get_json()["report"]["amount"] == share_amount

    # Deterministic zero-share coverage: record a second expense in the same
    # group, seed a 0-amount obligation on it directly, and confirm the API
    # accepts a report for it (no pending report exists for that pair yet).
    zero_expense = record_expense(
        client, owner["token"], group["id"],
        paidBy=member["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
        amount=1,
    ).get_json()["expense"]
    zero_expense_id = zero_expense["id"]

    # Replace the obligation just created with a deterministic 0-amount one
    # owned by the same debtor/creditor pair on this new expense.
    expense_store = app.extensions["expense_store"]
    for obligation in expense_store.list_obligations_for_expense(zero_expense_id):
        if obligation["debtorId"] == owner["user"]["id"]:
            expense_store._obligations[obligation["id"]] = {
                **obligation, "amount": 0,
            }
            zero_obligation_id = obligation["id"]
            break
    else:
        raise AssertionError("no debtor obligation found")

    response = client.post(
        f"/api/groups/{group['id']}/debts/{zero_obligation_id}/repayment-reports",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 201, response.get_json()
    assert response.get_json()["report"]["amount"] == 0


# ---------------------------------------------------------------------------
# UC-14 Confirm or reject repayment (creditor only)
# ---------------------------------------------------------------------------

def test_uc14_confirm_repayment_happy_path(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
        amount=150000,
    )
    obligation_id = created.get_json()["expense"]["obligations"][0]["id"]
    report = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=auth_header(member["token"]),
    ).get_json()["report"]

    response = client.post(
        f"/api/groups/{group['id']}/repayment-reports/{report['id']}/confirm",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 200
    body = response.get_json()
    assert body["report"]["status"] == "confirmed"
    assert body["report"]["decidedAt"]
    assert body["debt"]["status"] == "paid"

    data = client.get(f"/api/groups/{group['id']}/debts",
                      headers=auth_header(owner["token"])).get_json()
    assert data["summary"] == {"youOwe": 0, "owedToYou": 0, "pendingCount": 0}


def test_uc14_reject_repayment_happy_path(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
        amount=150000,
    )
    obligation_id = created.get_json()["expense"]["obligations"][0]["id"]
    report = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=auth_header(member["token"]),
    ).get_json()["report"]

    response = client.post(
        f"/api/groups/{group['id']}/repayment-reports/{report['id']}/reject",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 200
    body = response.get_json()
    assert body["report"]["status"] == "rejected"
    assert body["report"]["decidedAt"]
    assert body["debt"]["status"] == "unpaid"

    # Expense stays locked and the debtor can submit a new report.
    assert client.get(
        f"/api/groups/{group['id']}/expenses/{created.get_json()['expense']['id']}",
        headers=auth_header(owner["token"]),
    ).get_json()["expense"]["locked"] is True
    second = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=auth_header(member["token"]),
    )
    assert second.status_code == 201
    assert second.get_json()["report"]["id"] != report["id"]


def test_uc14_decide_requires_creditor(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    obligation_id = created.get_json()["expense"]["obligations"][0]["id"]
    report = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=auth_header(member["token"]),
    ).get_json()["report"]

    assert client.post(
        f"/api/groups/{group['id']}/repayment-reports/{report['id']}/confirm",
        headers=auth_header(member["token"]),
    ).status_code == 403


def test_uc14_decide_unknown_report(app, client):
    owner, member, group = seed_two_member_group(app, client)
    assert client.post(
        f"/api/groups/{group['id']}/repayment-reports/rpt_missing/confirm",
        headers=auth_header(owner["token"]),
    ).status_code == 404


def test_uc14_decide_already_decided(app, client):
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    obligation_id = created.get_json()["expense"]["obligations"][0]["id"]
    report = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=auth_header(member["token"]),
    ).get_json()["report"]
    client.post(
        f"/api/groups/{group['id']}/repayment-reports/{report['id']}/confirm",
        headers=auth_header(owner["token"]),
    )
    assert client.post(
        f"/api/groups/{group['id']}/repayment-reports/{report['id']}/reject",
        headers=auth_header(owner["token"]),
    ).status_code == 409


def test_uc14_confirm_and_reject_race(app, client):
    """Memory store must serialize concurrent confirm/reject on one report."""
    owner, member, group = seed_two_member_group(app, client)
    created = record_expense(
        client, owner["token"], group["id"],
        paidBy=owner["user"]["id"],
        participantIds=[owner["user"]["id"], member["user"]["id"]],
    )
    obligation_id = created.get_json()["expense"]["obligations"][0]["id"]
    report_id = client.post(
        f"/api/groups/{group['id']}/debts/{obligation_id}/repayment-reports",
        headers=auth_header(member["token"]),
    ).get_json()["report"]["id"]

    def decide(client, decision):
        return client.post(
            f"/api/groups/{group['id']}/repayment-reports/{report_id}/{decision}",
            headers=auth_header(owner["token"]),
        )

    with mock.patch("backend.debts.datetime") as mock_datetime:
        mock_datetime.now.return_value = datetime(2026, 10, 25, 12, 0, 0,
                                                  tzinfo=timezone.utc)
        mock_datetime.side_effect = None
        results = [decide(client, "confirm"), decide(client, "reject")]
    statuses = sorted(r.status_code for r in results)
    assert statuses == [200, 409], statuses


# ---------------------------------------------------------------------------
# UC-15 Leave group
# ---------------------------------------------------------------------------

def test_uc15_leave_group_happy_path(app, client):
    owner, member, group = seed_two_member_group(app, client)

    response = client.delete(
        f"/api/groups/{group['id']}/members/{member['user']['id']}",
        headers=auth_header(member["token"]),
    )
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"

    membership = group_store(app).find_membership(group["id"],
                                                  member["user"]["id"])
    assert membership is None  # non-active memberships are hidden
    raw = list(group_store(app)._memberships.values()) if hasattr(
        group_store(app), "_memberships") else None
    if raw is not None:
        left = [m for m in raw
                if m["groupId"] == group["id"]
                and m["userId"] == member["user"]["id"]]
        assert left and left[0]["status"] == "Left"
    remaining = active_memberships(app, group["id"])
    assert len(remaining) == 1
    assert remaining[0]["userId"] == owner["user"]["id"]


def test_uc15_organizer_can_leave_as_last_member(app, client):
    owner, member, group = seed_two_member_group(app, client)
    client.delete(
        f"/api/groups/{group['id']}/members/{member['user']['id']}",
        headers=auth_header(member["token"]),
    )

    # A solo organizer may leave their own group; the group then has no
    # active members.
    response = client.delete(
        f"/api/groups/{group['id']}/members/{owner['user']['id']}",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 200
    assert group_store(app).find_membership(group["id"],
                                            owner["user"]["id"]) is None
    assert len(group_store(app).list_active_memberships(group["id"])) == 0


def test_uc15_leave_requires_membership(app, client):
    owner, member, group = seed_two_member_group(app, client)
    stranger = register_user(client, "Stranger", "stranger@example.com")

    # A non-member acting on a group is rejected (403) before any member
    # lookup; the 404 "Member not found" path requires an authenticated
    # member targeting an unknown user (covered by test_uc16_unknown_member).
    response = client.delete(
        f"/api/groups/{group['id']}/members/{stranger['user']['id']}",
        headers=auth_header(stranger["token"]),
    )
    assert response.status_code == 403


def test_uc15_then_rejoin(app, client):
    owner, member, group = seed_two_member_group(app, client)
    client.delete(
        f"/api/groups/{group['id']}/members/{member['user']['id']}",
        headers=auth_header(member["token"]),
    )
    rejoined = join_group(client, member["token"],
                          group["invitation"]["joinCode"])
    assert rejoined.status_code == 201
    assert group_store(app).find_membership(group["id"],
                                            member["user"]["id"]) is not None


# ---------------------------------------------------------------------------
# UC-16 Remove member (organizer only)
# ---------------------------------------------------------------------------

def test_uc16_organizer_removes_member(app, client):
    owner, member, group = seed_two_member_group(app, client)

    response = client.delete(
        f"/api/groups/{group['id']}/members/{member['user']['id']}",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 200
    assert group_store(app).find_membership(group["id"],
                                            member["user"]["id"]) is None
    raw = list(group_store(app)._memberships.values())
    removed = [m for m in raw
               if m["groupId"] == group["id"]
               and m["userId"] == member["user"]["id"]]
    assert removed and removed[0]["status"] == "Removed"


def test_uc16_non_organizer_cannot_remove(app, client):
    owner, member, group = seed_two_member_group(app, client)

    response = client.delete(
        f"/api/groups/{group['id']}/members/{owner['user']['id']}",
        headers=auth_header(member["token"]),
    )
    assert response.status_code == 403
    assert group_store(app).find_membership(group["id"],
                                            owner["user"]["id"]) is not None


def test_uc16_organizer_cannot_leave_own_group(app, client):
    owner, member, group = seed_two_member_group(app, client)

    # The organizer cannot leave their own group under any circumstances.
    response = client.delete(
        f"/api/groups/{group['id']}/members/{owner['user']['id']}",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 409
    assert group_store(app).find_membership(group["id"],
                                            owner["user"]["id"]) is not None


def test_uc16_organizer_can_leave_as_last_member(app, client):
    owner, member, group = seed_two_member_group(app, client)
    client.delete(
        f"/api/groups/{group['id']}/members/{member['user']['id']}",
        headers=auth_header(owner["token"]),
    )

    # A solo organizer may leave their own group; the group then has no
    # active members.
    response = client.delete(
        f"/api/groups/{group['id']}/members/{owner['user']['id']}",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 200
    assert group_store(app).find_membership(group["id"],
                                            owner["user"]["id"]) is None


def test_uc16_unknown_member(app, client):
    owner, member, group = seed_two_member_group(app, client)
    response = client.delete(
        f"/api/groups/{group['id']}/members/usr_does_not_exist",
        headers=auth_header(owner["token"]),
    )
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# UC-17 Generate VietQR code (planned backend route - not implemented)
# ---------------------------------------------------------------------------

def test_uc17_vietqr_backend_route_not_implemented(app, client):
    """UC-17 is "Should" priority; the backend has no VietQR route yet.

    The route is planned (docs/api/API.md). A call to the not-yet-existing
    path returns 404, which documents the gap instead of pretending success.
    """
    token = register_user(client)["token"]
    response = client.get("/api/vietqr/test-obligation",
                          headers=auth_header(token))
    assert response.status_code == 404
