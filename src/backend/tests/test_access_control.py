from datetime import datetime, timezone

import pytest

from conftest import auth_header


@pytest.mark.parametrize("path", ["members", "invitation", "expenses/missing", "debts"])
def test_inactive_members_cannot_access_group_data(seeded_app, client, register_user, path):
    former = register_user(email="former@example.com")
    seeded_app.extensions["group_store"].create_membership({
        "id": "mem_former", "groupId": "grp_test", "userId": former["user"]["id"],
        "role": "Member", "status": "Left", "createdAt": datetime.now(timezone.utc).isoformat(),
    })

    response = client.get(f"/api/groups/grp_test/{path}", headers=auth_header(former["token"]))
    assert response.status_code == 403
    assert response.json["error"]["code"] == "forbidden"
