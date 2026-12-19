import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root
ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(ENV_PATH)

from flask import Flask, Response, jsonify, request
from pymongo.errors import PyMongoError
from werkzeug.exceptions import HTTPException

from database.connection import connect_database

from .auth import auth_bp, seed_demo_user
from .debts import debts_bp
from .vietqr import vietqr_bp
from .errors import ApiError
from .expenses import expenses_bp
from .groups import groups_bp
from .store import (
    MemoryExpenseStore, MemoryGroupStore, MemoryUserStore,
    MongoExpenseStore, MongoGroupStore, MongoUserStore,
)
from .users import users_bp
from .invitations import invitations_bp

def _split_origins(value: str) -> list[str]:
    return [origin.strip() for origin in value.split(",") if origin.strip()]


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)

    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        SESSION_MAX_AGE_SECONDS=int(
            os.environ.get("SESSION_MAX_AGE_SECONDS", str(60 * 60 * 24 * 7))
        ),
        MONGO_URI=(
            os.environ.get("MONGODB_URI")
            or os.environ.get("MONGO_URI")
        ),
        MONGO_DB_NAME=os.environ.get("MONGO_DB_NAME", "splitnest"),
        GROUP_INVITATION_DURATION_DAYS=int(
            os.environ.get("GROUP_INVITATION_DURATION_DAYS", "7")
        ),
        GROUP_MAX_MEMBER=int(os.environ.get("GROUP_MAX_MEMBER", "50")),
        PUBLIC_APP_URL=os.environ.get(
            "PUBLIC_APP_URL", "http://localhost:5173"
        ),
        USER_STORE=os.environ.get("USER_STORE", "").strip().lower(),
        SEED_DEMO_USER=os.environ.get("SEED_DEMO_USER", "false").lower()
        in {"1", "true", "yes"},
        CORS_ORIGINS=_split_origins(
            os.environ.get(
                "CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173",
            )
        ),
    )

    if test_config:
        app.config.update(test_config)

    # Reject insecure or missing session secrets in production-like deployments.
    # Local memory-store and test runs may fall back to a development default.
    if not app.config.get("SECRET_KEY"):
        if app.testing or app.config.get("USER_STORE") == "memory":
            app.config["SECRET_KEY"] = "splitnest-local-development-secret"
        else:
            raise RuntimeError(
                "SECRET_KEY must be set via environment variable. "
                "See .env.example for required production settings."
            )
    elif (
        app.config["SECRET_KEY"] == "splitnest-local-development-secret"
        and not app.testing
        and app.config.get("USER_STORE") != "memory"
    ):
        raise RuntimeError(
            "SECRET_KEY is using the insecure development default. "
            "Set SECRET_KEY to a long random production value."
        )

    uri = (app.config.get("MONGO_URI") or "").strip()
    use_memory = app.config["USER_STORE"] == "memory" or (app.testing and not uri)
    database = None
    try:
        if use_memory:
            stores = MemoryUserStore(), MemoryGroupStore(), MemoryExpenseStore()
        else:
            if not uri:
                raise RuntimeError(
                    "MongoDB is not configured. Set MONGODB_URI or MONGO_URI, "
                    "or set USER_STORE=memory for temporary local data."
                )
            database = connect_database(uri, app.config["MONGO_DB_NAME"])
            stores = (
                MongoUserStore(db=database),
                MongoGroupStore(db=database),
                MongoExpenseStore(database),
            )

        user_store, group_store, expense_store = stores
        app.extensions.update(user_store=user_store, group_store=group_store, expense_store=expense_store)
        if app.config.get("SEED_DEMO_USER"):
            seed_demo_user(user_store)
    except Exception:
        if database is not None:
            database.client.close()
        raise

    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(groups_bp)
    app.register_blueprint(invitations_bp)
    app.register_blueprint(expenses_bp)
    app.register_blueprint(debts_bp)
    app.register_blueprint(vietqr_bp)

    @app.get("/health")
    def health() -> Response:
        store_type = "memory" if use_memory else "mongodb"
        return jsonify(status="ok", storage=store_type)

    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError):
        return error.to_response()

    @app.errorhandler(PyMongoError)
    def handle_database_error(error: PyMongoError):
        app.logger.exception("MongoDB request failed")
        return (
            jsonify(
                error={
                    "code": "database_unavailable",
                    "message": "The database is temporarily unavailable. Please try again.",
                }
            ),
            503,
        )

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        if request.path.startswith("/api/"):
            return (
                jsonify(
                    error={
                        "code": error.name.lower().replace(" ", "_"),
                        "message": error.description,
                    }
                ),
                error.code,
            )
        return error

    @app.after_request
    def add_cors_headers(response: Response) -> Response:
        origin = request.headers.get("Origin")
        if origin and origin in app.config["CORS_ORIGINS"]:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Vary"] = "Origin"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
            response.headers["Access-Control-Allow-Methods"] = (
                "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            )
            response.headers["Access-Control-Max-Age"] = "600"
        return response

    return app
