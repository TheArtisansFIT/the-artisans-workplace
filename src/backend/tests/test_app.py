import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import MagicMock, patch

import pytest
from flask.testing import FlaskClient
from pymongo.errors import ConnectionFailure

from backend.app import create_app


@pytest.fixture
def client() -> FlaskClient:
    app = create_app(
        {"TESTING": True, "SEED_DEMO_USER": False, "MONGO_URI": None}
    )
    return app.test_client()


def test_get_health_returns_json_status(client: FlaskClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.is_json
    assert response.get_json() == {"status": "ok", "storage": "memory"}


def test_post_health_returns_method_not_allowed(client: FlaskClient) -> None:
    response = client.post("/health")

    assert response.status_code == 405


def test_unknown_route_returns_not_found(client: FlaskClient) -> None:
    response = client.get("/unknown")

    assert response.status_code == 404


def test_non_test_app_requires_database_or_explicit_memory_store() -> None:
    with pytest.raises(RuntimeError, match="MongoDB is not configured"):
        create_app(
            {
                "SECRET_KEY": "test-production-secret",
                "MONGO_URI": None,
                "USER_STORE": "",
                "SEED_DEMO_USER": False,
            }
        )


def test_memory_store_must_be_explicit_outside_tests() -> None:
    app = create_app(
        {
            "MONGO_URI": None,
            "USER_STORE": "memory",
            "SEED_DEMO_USER": False,
        }
    )

    assert app.test_client().get("/health").get_json()["storage"] == "memory"


def test_explicit_memory_ignores_configured_mongo_uri():
    with patch("database.connection.MongoClient") as mongo:
        app = create_app({"USER_STORE": "memory", "MONGO_URI": "mongodb://unused", "SEED_DEMO_USER": False})
        assert app.test_client().get("/health").json["storage"] == "memory"
        mongo.assert_not_called()


def test_memory_startup_without_mongo_in_a_fresh_process():
    env = {**os.environ, "USER_STORE": "memory", "MONGO_URI": "", "MONGODB_URI": "", "SEED_DEMO_USER": "false"}
    src = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "-c", "from backend.app import create_app; "
         "assert create_app().test_client().get('/health').json['storage'] == 'memory'"],
        cwd=src, env=env, capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 0, result.stderr


def test_mongo_stores_share_one_connection_using_effective_settings(monkeypatch):
    monkeypatch.setenv("MONGODB_URI", "mongodb://other")
    client = MagicMock()
    db = client.get_database.return_value
    db.client = client
    db["group_memberships"].index_information.return_value = {}
    with patch("database.connection.MongoClient", return_value=client) as mongo:
        app = create_app({"SECRET_KEY": "test-production-secret", "MONGO_URI": "mongodb://effective", "MONGO_DB_NAME": "effective", "USER_STORE": "", "SEED_DEMO_USER": False})
    mongo.assert_called_once()
    assert mongo.call_args.args == ("mongodb://effective",)
    assert client.get_database.call_args.args == ("effective",)
    client.admin.command.assert_called_once_with("ping")
    assert all(app.extensions[key]._client is client for key in ("user_store", "group_store", "expense_store"))
    assert app.test_client().get("/health").json["storage"] == "mongodb"
    client.admin.command.assert_called_once_with("ping")


def test_failed_mongo_ping_closes_client_and_fails_startup():
    client = MagicMock()
    client.admin.command.side_effect = ConnectionFailure("unavailable")
    with patch("database.connection.MongoClient", return_value=client):
        with pytest.raises(ConnectionFailure):
            create_app({"SECRET_KEY": "test-production-secret", "USER_STORE": "", "MONGO_URI": "mongodb://unused", "SEED_DEMO_USER": False})
    client.close.assert_called_once()


def test_failed_store_initialization_closes_shared_client():
    with patch("database.connection.MongoClient") as mongo:
        client = mongo.return_value
        db = client.get_database.return_value
        db.client = client
        with patch("backend.app.MongoUserStore", side_effect=RuntimeError("boom")):
            with pytest.raises(RuntimeError, match="boom"):
                create_app({"SECRET_KEY": "test-production-secret", "USER_STORE": "", "MONGO_URI": "mongodb://unused", "SEED_DEMO_USER": False})
    client.close.assert_called_once()
