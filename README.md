# the-artisans-workplace

SplitNest — a shared expense tracker for groups.

Live demo:
- Backend: https://splitnest-1pic.onrender.com
- Frontend: https://splitnest-frontend-six.vercel.app/
  - Alternate: https://vercel.com/pestiveinvasions-projects/splitnest-frontend/G3N6tVLopM6QRu6MuFsHhTamLQ9u

> **Local development only.** This guide helps you run SplitNest locally. The Flask development server and Vite dev server are not for production, and the project is **not production-ready**.

Detailed references:
- API reference (implemented, planned, and known gaps): `docs/api/API.md`
- Backend details: `src/backend/README.md`
- Frontend details (screens, routes, mock data): `src/frontend/README.md`

---

## Project architecture and local services

SplitNest runs as three pieces:

| Service | Technology | Directory | Local URL |
|---------|------------|-----------|-----------|
| Backend API | Flask (Python) | `src/backend` | http://127.0.0.1:5000 |
| Frontend | React 19 + Vite | `src/frontend` | http://localhost:5173 |
| Database | MongoDB | — | required (local server or Atlas cluster) |

The Vite dev server proxies `/api` and `/health` to `http://127.0.0.1:5000`, so the frontend can use relative API URLs during development.

**MongoDB is required to start the backend.** `src/database/connection.py` raises `ValueError` when neither `MONGODB_URI` nor `MONGO_URI` is set, and `src/backend/app.py` imports that module at startup and pings MongoDB before serving requests. This applies even when `USER_STORE=memory` — the in-memory store is used only by the test suite, which stubs the database connection. A real local run therefore needs a reachable MongoDB.

MongoDB can be a local server (`mongodb://localhost:27017`) or a MongoDB Atlas cluster (`mongodb+srv://…`). The repository's local `.env` is configured for an Atlas cluster.

---

## Prerequisites

| Tool | Version requirement | Verified locally | Purpose |
|------|---------------------|------------------|---------|
| Python | 3.10 or newer, with `pip` | Python 3.13.14 (CI pins 3.12) | Backend runtime |
| pip | bundled with Python | yes | Install backend dependencies |
| Node.js | not pinned in repo; CI uses Node 22 | Node v24.21.0, npm 11.19.0 | Frontend runtime and package manager |
| npm | bundled with Node | yes | Install frontend dependencies |
| Git | any recent version | yes | Clone the repository |
| MongoDB | reachable server; must support multi-document transactions (replica set) for settlement/repayment features | local `mongod` binary not verified | Persistent data store — required by the backend |

Multi-document transactions (used by settlement/repayment features) require MongoDB to support transactions — for example, a replica set. A standalone local `mongod` without replica-set support may not.

---

## Environment variables

All backend variables are read from a `.env` file at the repository root (`src/backend/app.py` loads it via `load_dotenv`). The `.env` file is **gitignored** and is not committed, and there is **no tracked `.env.example`**, so you must create `.env` yourself.

> Never expose real secrets. Use placeholder values below. Do not copy the real credentials from any local `.env` into this document or into version control.

### Backend (`src/backend/app.py`)

| Variable | Required? | Purpose | Default | Example value |
|----------|-----------|---------|---------|---------------|
| `MONGODB_URI` (or `MONGO_URI`) | **Yes** | MongoDB connection string. The backend pings MongoDB on startup and fails fast if unreachable. | none | `mongodb://localhost:27017` or `mongodb+srv://<user>:<pass>@<cluster>.mongodb.net/?retryWrites=true&w=majority` |
| `MONGO_DB_NAME` | No | Database name | `splitnest` | `splitnest` |
| `SECRET_KEY` | No | Signs session tokens | `splitnest-local-development-secret` | a long random string |
| `SESSION_MAX_AGE_SECONDS` | No | Session lifetime in seconds | `604800` (7 days) | `604800` |
| `SEED_DEMO_USER` | No | Seed the demo account on startup when missing | `true` | `true` or `false` |
| `CORS_ORIGINS` | No | Allowed browser origins | `http://localhost:5173,http://127.0.0.1:5173` | `http://localhost:5173,http://127.0.0.1:5173` |
| `GROUP_INVITATION_DURATION_DAYS` | No | Invitation validity, in days | `7` | `7` |
| `GROUP_MAX_MEMBER` | No | Member capacity stored on group creation | `50` | `50` |
| `PUBLIC_APP_URL` | No | Base URL for invitation join links | `http://localhost:5173` | `http://localhost:5173` |
| `USER_STORE` | No | Storage backend. `memory` uses the in-memory store | unset | `memory` |

`USER_STORE=memory` is honored only after the app imports successfully, and importing the app still requires `MONGODB_URI`/`MONGO_URI` to be set. For a normal `flask run`, configure MongoDB and leave `USER_STORE` unset (the Mongo store is used).

### Frontend (`src/frontend/vite.config.js`)

| Variable | Required? | Purpose | Default |
|----------|-----------|---------|---------|
| `VITE_API_BASE_URL` | No | API origin for frontend service calls | `/api` (Vite proxies `/api` to `http://localhost:5000`) |

### Demo account

When `SEED_DEMO_USER=true` (default), the backend seeds the sample demo
account (`minh.le@example.com` / `password123`) on startup if it is missing.

All six demo/test accounts (Minh, Alice, Bob, Charlie, David, and the
`existing@example.com` duplicate-registration fixture) are seeded by running
the database initialization script with the local-only flag:

```sh
python src/database/initialize.py --seed-demo
```

This is a **demo credential only — development only**. Do not use it in
production. Set `SEED_DEMO_USER=false` outside local development.

### Example `.env` (placeholders only — do not commit)

```ini
# MongoDB is required to start the backend
MONGODB_URI="mongodb://localhost:27017"
MONGO_DB_NAME=splitnest

# Session signing secret — change this outside local development
SECRET_KEY="replace-with-a-long-random-secret"

# Demo account (minh.le@example.com / password123)
SEED_DEMO_USER=true

# CORS (Vite dev server runs on 5173)
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

For MongoDB Atlas, replace `MONGODB_URI` with your Atlas connection string, add the backend host to Atlas Network Access, create a database user, and URL-encode special characters in the username/password (per `src/backend/README.md`).

---

## Dependencies and installation

### Backend — `src/backend/requirements.txt`

| Package | Version constraint |
|---------|--------------------|
| Flask | `>=3.1,<4` |
| pymongo | `>=4.8,<5` |
| gunicorn | — |
| python-dotenv | — |

From the repository root, with a virtual environment activated (see Setup):

```sh
python -m pip install -r src/backend/requirements.txt
```

### Backend (tests only) — `src/backend/requirements-dev.txt`

| Package | Version constraint |
|---------|--------------------|
| pytest | `>=8,<9` |
| pytest-cov | `>=5,<7` |

```sh
python -m pip install -r src/backend/requirements-dev.txt
```

### Frontend — `src/frontend/package.json`

Runtime: `react`, `react-dom`, `react-router-dom`, `lucide-react`.

Dev: `vite`, `jest`, `babel-jest`, `jest-environment-jsdom`, `@vitejs/plugin-react`, etc.

From the repository root:

```sh
cd src/frontend
npm install
cd ../..
```

---

## Setup — step by step

Run from the repository root.

### 1. Clone the repository

```sh
git clone <repository-url>
cd the-artisans-workplace
```

### 2. Create and activate a Python virtual environment

```sh
python -m venv .venv
```

| Shell | Activation command |
|-------|--------------------|
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |
| Windows Command Prompt | `.venv\Scripts\activate.bat` |
| macOS / Linux | `source .venv/bin/activate` |

If PowerShell blocks script execution, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` and retry activation.

### 3. Install backend dependencies

From the repository root, with the virtual environment active:

```sh
python -m pip install -r src/backend/requirements.txt
```

Install `src/backend/requirements-dev.txt` as well if you want to run the test suite.

### 4. Create the environment file

Create `.env` at the repository root using the example in the Environment variables section. You must provide a reachable `MONGODB_URI` (local or Atlas).

### 5. Install frontend dependencies

From the repository root:

```sh
cd src/frontend
npm install
cd ../..
```

### 6. Initialize the database (MongoDB)

Create collections, validators, and indexes, and seed the demo/test accounts,
before the app relies on persisted data. From the repository root:

```sh
python src/database/initialize.py
```

This is a one-time setup step, safe to re-run, and must never run on app boot.
It requires a reachable MongoDB (`MONGODB_URI` in `.env`). For a local demo
database only, run `python src/database/initialize.py --seed-demo` to seed the
six demo/test accounts:

| Account | Email | Password | Notes |
|---|---|---|---|
| Minh (demo owner) | `minh.le@example.com` | `password123` | Group owner; bank details configured |
| Alice (Organizer) | `alice.nguyen@example.com` | `SecurePass123` | Bank details configured |
| Bob (Member) | `bob@example.com` | `Demo123` | Bank details configured |
| Charlie (Member) | `charlie@example.com` | `Demo123` | No bank details |
| David (nonmember) | `david@example.com` | `Demo123` | Not a member of any group |
| Existing account | `existing@example.com` | `Demo123` | Duplicate-registration fixture |

Existing accounts, passwords, bank details, groups, and memberships are never
overwritten, so re-running the command is idempotent.

> Use `python src/database/initialize.py` for schema and index setup. Add `--seed-demo` only when you want demo data locally.

Multi-document transactions (used by settlement/repayment features) require MongoDB to support transactions — for example, a replica set. A standalone local `mongod` without replica-set support may not.

---

## Run commands

Open two terminals.

Terminal 1 — backend (from `src`):

```sh
cd src
python -m flask --env-file ../.env --app backend.app:create_app run
```

The Flask development server starts on `http://127.0.0.1:5000`. (`src/backend/app.py` also loads the repository-root `.env` automatically.)

Terminal 2 — frontend (from the repository root):

```sh
cd src/frontend
npm run dev
```

Vite starts on `http://localhost:5173` and proxies `/api` (and `/health`) to `http://127.0.0.1:5000`, so the frontend can use relative API URLs.

| What | Directory | Command |
|------|-----------|---------|
| Backend | `src` | `python -m flask --env-file ../.env --app backend.app:create_app run` |
| Frontend | `src/frontend` | `npm run dev` |
| Backend tests | repository root | `python -m pytest` |
| Frontend build | `src/frontend` | `npm run build` |
| Frontend preview | `src/frontend` | `npm run preview` |

The Flask development server and Vite dev server are for local development only, not production.

---

## Verification

Run the same static-analysis commands as CI from the repository root after
installing the backend development and frontend dependencies:

```sh
python -m ruff check src/backend src/database
npm --prefix src/frontend run lint
```

### 1. Backend health check

With the backend running:

```sh
curl -i http://127.0.0.1:5000/health
```

Expected: HTTP `200 OK` and a JSON body reporting the active storage. With MongoDB configured:

```json
{"status": "ok", "storage": "mongodb"}
```

This was verified against the actual app: `/health` returns `200` with `{"status": "ok", "storage": "mongodb"}` when `MONGODB_URI` is set.

### 2. Frontend loads

Open `http://localhost:5173` in a browser. The Vite dev server serves the SplitNest screens.

### 3. Demo sign-in

With `SEED_DEMO_USER=true` and the backend running, sign in at `http://localhost:5173/login`:

- Email: `minh.le@example.com`
- Password: `password123`

### 4. Backend test suite

The suite uses Flask's test client and an in-memory test store, so it runs without MongoDB or a running API server:

```sh
python -m pip install -r src/backend/requirements-dev.txt
python -m pytest
```

This was verified: **102 passed, 6 skipped**. The 6 skipped tests (`test_debts_mongo.py`) require `SPLITNEST_TEST_MONGO_URI` pointing at a replica-set test instance; set that variable to run the replica-set integration tests.

---

## Implemented vs. mock vs. planned

- **Implemented backend routes:** health, auth (register/login/logout/me), users/me and bank-details, groups, group invitations, group members, expenses (CRUD), debts, repayment reports. Sessions are server-side and signed with `SECRET_KEY`. The full route matrix is in `docs/api/API.md`.
- **Frontend using the real backend API:** authentication and bank-details only (`services/authService.js`, `services/httpClient.js`).
- **Frontend using local mocks (`src/frontend/data/seedData.js`):** groups, expenses, debts, members, and profile screens. These are not wired to the Flask API yet.
- **Planned (not implemented):** history, VietQR payment QR, membership admin (leave/remove member). See `docs/api/API.md` "Planned routes" and "Known gaps".

---

## Remaining limitations and unverified information

- **No tracked `.env.example` exists.** `.env` is gitignored and not committed; every developer must create it manually (example provided in the Environment variables section).
- **The repository's local `.env` contains real MongoDB Atlas credentials.** Do not copy or commit them. Use your own connection string or a placeholder.
- **Local `mongod` not verified.** It is unknown whether a MongoDB server binary is installed in this environment; the local `.env` uses an Atlas cluster instead.
- **MongoDB transactions** require a replica set; a standalone local `mongod` may not support settlement/repayment writes.
- **Python version:** CI pins Python 3.12; local verification ran on Python 3.13.14. The backend `README.md` requires 3.10+, which is satisfied, and import, `/health`, and the full test suite were verified on 3.13.14.
- **The demo credential is well-known.** `minh.le@example.com` / `password123` is seeded by default; set `SEED_DEMO_USER=false` and use a strong `SECRET_KEY` outside local development.
- **Not production-ready.** Do not claim the project is production-ready; use the dev servers for local development only.

---

## Related documentation

- `docs/api/API.md` — SplitNest API reference: route matrix, implemented/planned status, known gaps
- `src/backend/README.md` — backend setup, account/group/expense/debt API details, MongoDB setup
- `src/frontend/README.md` — frontend setup, screens and routes, data and API integration, demo account
