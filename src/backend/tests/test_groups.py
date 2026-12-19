from flask import Flask
from flask.testing import FlaskClient

from conftest import OTHER_USER_ID, TEST_GROUP_ID, TEST_USER_ID


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def create_group(client: FlaskClient, token: str, **overrides):
    payload = {"name": "Da Lat trip 2026", "description": "A long weekend", **overrides}
    return client.post("/api/groups", json=payload, headers=auth_header(token))


def test_create_group_requires_authentication(client: FlaskClient) -> None:
    response = client.post("/api/groups", json={"name": "Da Lat trip 2026"})

    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "unauthorized"


def test_create_group_rejects_missing_name(
    client: FlaskClient, register_user
) -> None:
    token = register_user()["token"]

    response = client.post("/api/groups", json={}, headers=auth_header(token))

    assert response.status_code == 400
    fields = response.get_json()["error"]["fields"]
    assert fields == {"name": "Enter a group name."}


def test_create_group_rejects_short_name(client: FlaskClient, register_user) -> None:
    token = register_user()["token"]

    response = create_group(client, token, name="A")

    assert response.status_code == 400
    assert "name" in response.get_json()["error"]["fields"]


def test_create_group_rejects_long_name_and_description(
    client: FlaskClient, register_user
) -> None:
    token = register_user()["token"]

    response = create_group(client, token, name="x" * 101, description="y" * 201)

    assert response.status_code == 400
    assert set(response.get_json()["error"]["fields"]) == {"name", "description"}


def test_create_group_accepts_name_only(
    client: FlaskClient, register_user
) -> None:
    token = register_user()["token"]

    response = client.post(
        "/api/groups",
        json={"name": "Name only"},
        headers=auth_header(token),
    )

    assert response.status_code == 201
    assert response.get_json()["group"]["description"] == ""


def test_create_group_records_creator_membership_and_invitation(
    app: Flask, client: FlaskClient, register_user
) -> None:
    session = register_user()
    token = session["token"]
    user_id = session["user"]["id"]

    response = create_group(client, token)

    assert response.status_code == 201
    group = response.get_json()["group"]
    assert group["id"].startswith("grp_")
    assert group["name"] == "Da Lat trip 2026"
    assert group["description"] == "A long weekend"
    assert group["creatorId"] == user_id
    assert group["memberIds"] == [user_id]
    assert group["maxMember"] == 50
    assert group["invitation"]["joinCode"]
    assert len(group["invitation"]["joinCode"]) <= 15
    assert group["invitation"]["durationDays"] == 7
    assert group["invitation"]["expiresAt"] > group["invitation"]["createdAt"]

    store = app.extensions["group_store"]
    stored_group = store.find_group(group["id"])
    membership = store.find_membership(group["id"], user_id)
    invitation = store.find_invitation_for_group(group["id"])

    assert stored_group is not None
    assert stored_group["name"] == "Da Lat trip 2026"
    assert membership is not None
    assert membership["role"] == "Organizer"
    assert membership["status"] == "Active"
    assert invitation is not None
    assert invitation["joinCode"] == group["invitation"]["joinCode"]


def test_create_group_generates_unique_ids_and_join_codes(
    client: FlaskClient, register_user
) -> None:
    token = register_user()["token"]

    first = create_group(client, token, name="First group").get_json()["group"]
    second = create_group(client, token, name="Second group").get_json()["group"]

    assert first["id"] != second["id"]
    assert first["invitation"]["joinCode"] != second["invitation"]["joinCode"]


def test_group_response_excludes_bank_details(
    client: FlaskClient, register_user
) -> None:
    token = register_user()["token"]
    client.put(
        "/api/users/me/bank-details",
        json={
            "bankName": "Vietcombank",
            "accountNumber": "0123456789",
            "accountHolder": "LE QUANG MINH",
        },
        headers=auth_header(token),
    )

    response = create_group(client, token)

    assert response.status_code == 201
    assert "bankDetails" not in response.get_data(as_text=True)
    assert "bankName" not in response.get_data(as_text=True)
    assert "accountNumber" not in response.get_data(as_text=True)
    assert "accountHolder" not in response.get_data(as_text=True)


def test_organizer_can_remove_another_member(seeded_app, client, auth_headers) -> None:
    response = client.delete(
        f"/api/groups/{TEST_GROUP_ID}/members/{OTHER_USER_ID}",
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"

    store = seeded_app.extensions["group_store"]
    assert store.find_membership(TEST_GROUP_ID, OTHER_USER_ID) is None
    remaining = store.list_active_memberships(TEST_GROUP_ID)
    assert len(remaining) == 1
    assert remaining[0]["userId"] == TEST_USER_ID


def test_member_can_leave_themselves(seeded_app, client, other_auth_headers) -> None:
    response = client.delete(
        f"/api/groups/{TEST_GROUP_ID}/members/{OTHER_USER_ID}",
        headers=other_auth_headers,
    )
    assert response.status_code == 200

    store = seeded_app.extensions["group_store"]
    assert store.find_membership(TEST_GROUP_ID, OTHER_USER_ID) is None


def test_non_organizer_cannot_remove_another_member(
    seeded_app, client, other_auth_headers
) -> None:
    response = client.delete(
        f"/api/groups/{TEST_GROUP_ID}/members/{TEST_USER_ID}",
        headers=other_auth_headers,
    )
    assert response.status_code == 403
    assert response.get_json()["error"]["code"] == "forbidden"

    store = seeded_app.extensions["group_store"]
    assert store.find_membership(TEST_GROUP_ID, TEST_USER_ID) is not None


def test_organizer_can_leave_own_group_as_last_member(
    seeded_app, client, auth_headers, other_token
) -> None:
    # Remove the other member first so the organizer is the last member.
    client.delete(
        f"/api/groups/{TEST_GROUP_ID}/members/{OTHER_USER_ID}",
        headers=auth_headers,
    )

    # A solo organizer may leave their own group; the group then has no
    # active members.
    response = client.delete(
        f"/api/groups/{TEST_GROUP_ID}/members/{TEST_USER_ID}",
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"

    store = seeded_app.extensions["group_store"]
    assert store.find_membership(TEST_GROUP_ID, TEST_USER_ID) is None
    assert len(store.list_active_memberships(TEST_GROUP_ID)) == 0


def test_organizer_cannot_leave_own_group_when_not_last(
    seeded_app, client, auth_headers
) -> None:
    # The organizer cannot leave while other members are present.
    response = client.delete(
        f"/api/groups/{TEST_GROUP_ID}/members/{TEST_USER_ID}",
        headers=auth_headers,
    )
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "conflict"

    store = seeded_app.extensions["group_store"]
    assert store.find_membership(TEST_GROUP_ID, TEST_USER_ID) is not None
    remaining = store.list_active_memberships(TEST_GROUP_ID)
    assert len(remaining) == 2


def test_remove_nonexistent_member_returns_404(seeded_app, client, auth_headers) -> None:
    response = client.delete(
        "/api/groups/grp_test/members/usr_does_not_exist",
        headers=auth_headers,
    )
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "not_found"


def test_remove_member_requires_authentication(client: FlaskClient) -> None:
    response = client.delete(f"/api/groups/{TEST_GROUP_ID}/members/{OTHER_USER_ID}")
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "unauthorized"


def test_create_group_member_ids_match_active_memberships(app, client, register_user):
    session = register_user()
    token = session["token"]
    user_id = session["user"]["id"]

    response = create_group(client, token)
    assert response.status_code == 201
    group = response.get_json()["group"]

    store = app.extensions["group_store"]
    active_ids = [m["userId"] for m in store.list_active_memberships(group["id"])]

    # The API response must reflect the store's active memberships, not only the
    # creator. At creation time that is just the organizer.
    assert group["memberIds"] == active_ids
    assert group["memberIds"] == [user_id]


def test_find_group_member_ids_exclude_inactive_members(app, client, register_user):
    session = register_user()
    token = session["token"]
    user_id = session["user"]["id"]

    response = create_group(client, token)
    assert response.status_code == 201
    group_id = response.get_json()["group"]["id"]

    store = app.extensions["group_store"]

    # An active member joins.
    store.create_membership(
        {
            "id": "mem_active",
            "groupId": group_id,
            "userId": "usr_active",
            "role": "Member",
            "status": "Active",
            "createdAt": "2026-11-24T10:00:00+00:00",
        }
    )
    # A left/inactive member must not inflate the count.
    store.create_membership(
        {
            "id": "mem_left",
            "groupId": group_id,
            "userId": "usr_left",
            "role": "Member",
            "status": "Left",
            "createdAt": "2026-11-24T10:00:00+00:00",
        }
    )

    group = store.find_group(group_id)

    assert set(group["memberIds"]) == {user_id, "usr_active"}
    assert "usr_left" not in group["memberIds"]
    assert len(group["memberIds"]) == 2
