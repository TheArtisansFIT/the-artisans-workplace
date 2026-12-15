from flask.testing import FlaskClient


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def save_bank_details(client: FlaskClient, token: str, **overrides):
    payload = {
        "bankName": "Vietcombank",
        "accountNumber": "0123456789",
        "accountHolder": "LE QUANG MINH",
        **overrides,
    }
    return client.put(
        "/api/users/me/bank-details",
        json=payload,
        headers=auth_header(token),
    )


def test_bank_details_require_authentication(client: FlaskClient) -> None:
    response = client.put(
        "/api/users/me/bank-details",
        json={
            "bankName": "Vietcombank",
            "accountNumber": "0123456789",
            "accountHolder": "LE QUANG MINH",
        },
    )

    assert response.status_code == 401


def test_user_can_save_and_view_bank_details(
    client: FlaskClient, register_user
) -> None:
    session = register_user()
    token = session["token"]

    saved = save_bank_details(client, token)

    assert saved.status_code == 200
    saved_user = saved.get_json()["user"]
    assert saved_user["bankName"] == "Vietcombank"
    assert saved_user["accountNumber"] == "0123456789"
    assert saved_user["accountHolder"] == "LE QUANG MINH"
    assert "bankDetails" not in saved_user
    assert "bank_details" not in saved_user

    me = client.get("/api/users/me", headers=auth_header(token))
    me_user = me.get_json()["user"]
    assert me_user["bankName"] == "Vietcombank"
    assert me_user["accountNumber"] == "0123456789"
    assert me_user["accountHolder"] == "LE QUANG MINH"
    assert "bankDetails" not in me_user


def test_user_can_edit_bank_details(client: FlaskClient, register_user) -> None:
    token = register_user()["token"]

    save_bank_details(client, token)
    response = save_bank_details(client, token, bankName="MB Bank")

    assert response.status_code == 200
    user = response.get_json()["user"]
    assert user["bankName"] == "MB Bank"
    assert user["accountNumber"] == "0123456789"
    assert user["accountHolder"] == "LE QUANG MINH"
    assert "bankDetails" not in user


def test_profile_is_scoped_to_the_authenticated_account(client, register_user):
    owner = register_user()
    viewer = register_user(email="viewer@example.com")
    assert save_bank_details(client, owner["token"]).status_code == 200
    assert client.get("/api/users/me").status_code == 401

    response = client.get(
        "/api/users/me", headers=auth_header(viewer["token"]),
        query_string={"userId": owner["user"]["id"]},
    )
    assert response.status_code == 200
    assert response.json["user"]["id"] == viewer["user"]["id"]
    assert response.json["user"]["accountNumber"] is None


def test_bank_details_are_saved_as_a_complete_set(
    client: FlaskClient, register_user
) -> None:
    token = register_user()["token"]

    response = save_bank_details(client, token, accountHolder="")

    assert response.status_code == 400
    fields = response.get_json()["error"]["fields"]
    assert fields == {"accountHolder": "Enter the account holder name."}


def test_bank_details_reject_short_account_number(
    client: FlaskClient, register_user
) -> None:
    token = register_user()["token"]

    response = save_bank_details(client, token, accountNumber="123")

    assert response.status_code == 400
    assert "accountNumber" in response.get_json()["error"]["fields"]


def test_bank_account_number_at_storage_limit_stays_a_string(client, register_user):
    token = register_user()["token"]
    number = "0" * 39 + "1"
    saved = save_bank_details(client, token, accountNumber=f" {number} ")
    assert saved.status_code == 200 and saved.json["user"]["accountNumber"] == number
    invalid = save_bank_details(client, token, accountNumber=number + "2")
    assert invalid.status_code == 400 and "accountNumber" in invalid.json["error"]["fields"]


def test_user_can_remove_bank_details(
    client: FlaskClient, register_user
) -> None:
    token = register_user()["token"]
    save_bank_details(client, token)

    response = client.delete(
        "/api/users/me/bank-details", headers=auth_header(token)
    )

    assert response.status_code == 200
    removed_user = response.get_json()["user"]
    assert removed_user["bankName"] is None
    assert removed_user["accountNumber"] is None
    assert removed_user["accountHolder"] is None
    assert "bankDetails" not in removed_user
    me_user = client.get("/api/users/me", headers=auth_header(token)).get_json()["user"]
    assert me_user["bankName"] is None
    assert me_user["accountNumber"] is None
    assert me_user["accountHolder"] is None
    assert "bankDetails" not in me_user


def test_bank_details_cannot_be_edited_after_sign_out(
    client: FlaskClient, register_user
) -> None:
    token = register_user()["token"]
    client.post("/api/auth/logout", headers=auth_header(token))

    response = save_bank_details(client, token)

    assert response.status_code == 401
