# SplitNest

SplitNest is a shared expense tracker for groups. This repository contains its project documentation, React frontend, and Flask API.

## Prerequisites

- Python 3.10 or newer with `pip`

## Backend setup

Run the following commands from the repository root.

```sh
python -m venv .venv
```

Activate the virtual environment using the command for your shell.

| Shell | Command |
| --- | --- |
| Windows PowerShell | `.\.venv\bin\Activate.ps1` |
| macOS or Linux | `source .venv/bin/activate` |

Install the backend dependencies.

```sh
python -m pip install -r src/backend/requirements.txt
```

## Run locally

Copy `.env.example` to `.env` in the repository root, then set `MONGO_URI` to
your MongoDB connection string. For MongoDB Atlas, create a database user, allow
the backend host in Network Access, and replace the example URI; URL-encode
special characters in the username or password. The backend pings MongoDB on
startup and fails fast if the database is missing or unreachable instead of
silently switching to temporary storage. Collection indexes are provisioned by
`python src/database/initialize.py` (one-time setup, safe to re-run) rather than
on every boot. User records are mapped to the collection's validated snake_case
fields (`display_name`, `hashed_password`, and `created_at`) and mapped back to
the API's camelCase fields.

To run a temporary demo without MongoDB, set `USER_STORE=memory` in the
environment and run `python -m flask --app backend.app:create_app run` from
`src`. This mode takes precedence over a configured MongoDB URI and loses data
on restart. Otherwise, all three stores use the same client and database;
`MONGODB_URI` takes precedence over `MONGO_URI`.

From the `src` directory, start the development server.

```sh
cd src
python -m flask --env-file ../.env --app backend.app:create_app run
```

With Flask running, open `http://127.0.0.1:5000/health` in your browser or run this command in another terminal.

```sh
curl -i http://127.0.0.1:5000/health
```

The endpoint returns HTTP `200 OK` and reports which store is active. With
MongoDB active, it returns `{"status":"ok","storage":"mongodb"}`. In memory
mode, `storage` is `memory`. This endpoint does not ping MongoDB on each request.

```json
{"status": "ok", "storage": "mongodb"}
```

## Run tests

From the repository root, with the virtual environment active, install the test dependencies and run the suite.

```sh
python -m pip install -r src/backend/requirements-dev.txt
python -m pytest
```

The suite uses Flask's test client and an in-memory test store, so it runs
without starting MongoDB or the API server.

## Account API (UC-01 to UC-04)

The backend implements UC-01 registration, UC-02 sign-in, UC-03 sign-out, and
UC-04 bank details.
Accounts are stored in MongoDB when MongoDB storage is active. Registration
normalizes email addresses, rejects duplicates, hashes passwords, and
authenticates the user immediately. Sign-in verifies the saved password hash.
Sign-out invalidates the server-side session; if the request fails, the
frontend keeps the session and reports the error instead of claiming the user
was signed out. The sample account `minh.le@example.com` / `password123` is
seeded on startup unless `SEED_DEMO_USER=false`. All six demo/test accounts
(Minh, Alice, Bob, Charlie, David, and `existing@example.com`) are seeded by
running the database initialization script with the local-only flag:

```sh
python src/database/initialize.py --seed-demo
```

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/auth/register` | Create an account and return a session token |
| `POST` | `/api/auth/login` | Sign in with email and password |
| `POST` | `/api/auth/logout` | End the current session |
| `GET` | `/api/auth/me` | Return the signed-in identity for session restoration |
| `GET` | `/api/users/me` | Return the caller's profile, including saved bank details |
| `PUT` / `PATCH` | `/api/users/me/bank-details` | Save or edit bank details |
| `DELETE` | `/api/users/me/bank-details` | Remove saved bank details |

Protected routes expect `Authorization: Bearer <token>`. Passwords are stored
with Werkzeug password hashes, and the token is signed with `SECRET_KEY`.

Registration request:

```json
{
  "displayName": "Minh",
  "email": "minh@example.com",
  "password": "password123"
}
```

Successful registration and sign-in responses:

```json
{
  "token": "<signed token>",
  "user": {
    "id": "usr_…",
    "displayName": "Minh",
    "email": "minh@example.com",
    "memberSince": "2026-11-21"
  }
}
```

Bank details are omitted from all authentication responses. The caller's profile
and bank-detail mutation responses return `bankName`, `accountNumber`, and
`accountHolder` as flat fields (`null` when unset).

Bank details request:

```json
{
  "bankName": "Vietcombank",
  "accountNumber": "0123456789",
  "accountHolder": "LE QUANG MINH"
}
```

Errors use a consistent shape, with field messages when validation fails:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Please correct the highlighted fields.",
    "fields": {"password": "Use at least 6 characters."}
  }
}
```

## Group API (UC-05)

`POST /api/groups` creates a private group for the signed-in user. The creator
is recorded as the active organizer, and an initial invitation is created in
the same operation. Group data is stored in the `groups`, `group_memberships`,
and `group_invitations` collections.

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/groups` | Create a private group |

The request accepts a required `name` (2-100 characters) and an optional
`description` (up to 200 characters).

```json
{
  "name": "Da Lat trip 2026",
  "description": "A long weekend with shared food and coffee."
}
```

Successful response:

```json
{
  "group": {
    "id": "grp_…",
    "name": "Da Lat trip 2026",
    "description": "A long weekend with shared food and coffee.",
    "creatorId": "usr_…",
    "maxMember": 50,
    "createdAt": "2026-11-24T10:00:00+00:00",
    "memberIds": ["usr_…"],
    "invitation": {
      "joinCode": "4f2c9a1b7d",
      "durationDays": 7,
      "createdAt": "2026-11-24T10:00:00+00:00",
      "expiresAt": "2026-12-01T10:00:00+00:00"
    }
  }
}
```

The response does not include any user's bank details. Protected group routes
expect `Authorization: Bearer <token>`.

## Group invitations and members (UC-06 to UC-08)

These routes implement sharing an invitation, previewing it before joining, and
listing active group members. The frontend still uses seed data for these
screens; wiring to the API is pending.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/groups/{groupId}/invitation` | Organizer fetches the join code, link, and expiry |
| `GET` | `/api/invitations/{joinCode}` | Preview the group for a signed-in user |
| `POST` | `/api/invitations/{joinCode}/join` | Join, rejoin, or confirm an active membership |
| `GET` | `/api/groups/{groupId}/members` | List active members for an active member |

Only an active organizer can fetch a group's invitation. The response supplies
a `joinLink` built from `PUBLIC_APP_URL`; the frontend can encode that link into
a QR code, so the backend does not depend on a QR library.

```json
{
  "invitation": {
    "groupId": "grp_…",
    "joinCode": "4f2c9a1b7d",
    "joinLink": "http://localhost:5173/join/4f2c9a1b7d",
    "durationDays": 7,
    "createdAt": "2026-11-24T10:00:00+00:00",
    "expiresAt": "2026-12-01T10:00:00+00:00",
    "isExpired": false
  }
}
```

Any signed-in user can preview a valid invitation. The preview exposes only the
group name, description, creator, and member count. Unknown and expired codes
both return `404 not_found` without group data.

Joining returns `201` with a new active membership, or `200` when the caller is
already an active member. A former member who rejoins gets a new active
membership while the old `Left`/`Removed` record is preserved. Membership, join,
and member-list responses never include bank details.

The member list is ordered organizer first, then by join time and membership ID.
Only `Active` memberships appear, and emails are included but never bank details:

```json
{
  "members": [
    {
      "membershipId": "mem_…",
      "userId": "usr_…",
      "displayName": "Minh",
      "email": "minh@example.com",
      "role": "Organizer",
      "status": "Active",
      "joinedAt": "2026-11-24T10:00:00+00:00"
    }
  ]
}
```

## Expense API (UC-09 to UC-11)

The expense endpoints let group members record shared expenses, view an
expense's details with each participant's share and repayment obligation, and
edit or delete an expense while it remains unlocked. Expenses are stored in the
`expenses` collection and each non-payer participant's share is stored as a
repayment obligation in the `repayment_obligations` collection. Amounts are
whole VND and are split equally, with leftover đồng assigned one by one in
fixed member-ID order. A participant with a zero share still gets an obligation.
Creation and partial edits require at least one participant other than the payer.

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/groups/<group_id>/expenses` | Record a shared expense (UC-09) |
| `GET` | `/api/groups/<group_id>/expenses` | List a group's expenses |
| `GET` | `/api/groups/<group_id>/expenses/<expense_id>` | View expense details (UC-10) |
| `PUT` | `/api/groups/<group_id>/expenses/<expense_id>` | Edit an expense (UC-11) |
| `DELETE` | `/api/groups/<group_id>/expenses/<expense_id>` | Delete an expense (UC-11) |

The create request accepts a required `description` (up to 120 characters),
`amount` (whole đồng greater than 0), `date` (YYYY-MM-DD), `paidBy` (a group
member), and `participantIds` (at least one group member). Only active members
can read or record expenses. The response includes the expense and its
repayment obligations:

```json
{
  "expense": {
    "id": "exp_…",
    "groupId": "grp_…",
    "description": "Dinner at Bánh Xèo 46A",
    "amount": 150000,
    "date": "2026-10-25",
    "paidBy": "usr_…",
    "participantIds": ["usr_…", "usr_…"],
    "createdBy": "usr_…",
    "createdAt": "2026-10-25T19:42:00+00:00",
    "locked": false,
    "obligations": [
      {
        "id": "obg_…",
        "expenseId": "exp_…",
        "debtorId": "usr_…",
        "creditorId": "usr_…",
        "amount": 75000,
        "status": "unpaid",
        "createdAt": "2026-10-25T19:42:00+00:00"
      }
    ]
  }
}
```

An expense can only be edited or deleted by its creator, and only before any
repayment report has been submitted, including rejected reports. Protected routes expect
`Authorization: Bearer <token>`.

Expense detail reads return the expense and obligations from the same snapshot.
Edit responses return the expense and obligations saved by that edit, even if
another request changes them before the response is sent.

In MongoDB, obligation statuses are stored as `Outstanding`, `Pending
Confirmation`, and `Confirmed`; the API maps them to `unpaid`, `pending`, and
`paid`.

## Debt and repayment API (UC-12 to UC-14)

All routes require a bearer token and active membership in the requested group.

| Method | Path | Success |
| --- | --- | --- |
| `GET` | `/api/groups/{groupId}/debts` | `200`: caller's debts and summary |
| `POST` | `/api/groups/{groupId}/debts/{obligationId}/repayment-reports` | `201`: debtor reports full repayment |
| `POST` | `/api/groups/{groupId}/repayment-reports/{reportId}/confirm` | `200`: creditor confirms |
| `POST` | `/api/groups/{groupId}/repayment-reports/{reportId}/reject` | `200`: creditor rejects |

The list returns `{ "debts": [...], "summary": { "youOwe": 0,
"owedToYou": 0, "pendingCount": 0 } }`. Only obligations involving the caller
are returned. Pending and unpaid amounts count toward totals, paid amounts do
not, and opposite obligations are never offset. No bank details are returned.

Send a zero-byte body to report repayment (`{}` is rejected). The server takes
the full amount from the obligation. Write responses contain `report` and
`debt`; the debt list exposes the current pending report as `latestReport` so
the creditor can use its ID to confirm or reject. No payment metadata or
rejection reason is stored. Expense locking, reports, and obligation status
changes commit atomically. A rejected report doesn't unlock the expense.

| Obligation API status | MongoDB status |
| --- | --- |
| `unpaid` | `Outstanding` |
| `pending` | `Pending Confirmation` |
| `paid` | `Confirmed` |

Report statuses are `pending`, `confirmed`, and `rejected`. A nonempty report
body returns `400`; missing authentication returns `401`; membership or actor
violations return `403`; missing or cross-group IDs return `404`; stale or
duplicate transitions return `409`; database failures return `503`. See the
[API reference](../../docs/api/API.md#debt-and-repayment-api) for response fields.

### MongoDB setup and integration tests

MongoDB must support multi-document transactions (for example, a replica set).
From the repository root, run `python src/database/initialize.py` against the
target database before enabling settlement. The script replaces the old unique
report timestamp index with a non-unique index and enforces one pending report
per obligation. Resolve any legacy non-string report IDs or duplicate pending
reports before rerunning initialization.

To verify transactions, configure `SPLITNEST_TEST_MONGO_URI` for an isolated
replica-set test instance with permission to create and drop temporary
databases, then run:

```sh
python -m pytest src/backend/tests/test_debts_mongo.py
```

## Data model note

Application-generated identifiers are strings (`usr_...`, `grp_...`, and so
on). MongoDB `_id` values and every reference field such as `creator_id`,
`group_id`, `user_id`, `expense_id`, and `debtor_id` must use
`bsonType: "string"` in the collection validators. This matches the string user
IDs already used by `MongoUserStore` and the UUID-style identifiers in the PA3
data model.

The validators were previously inconsistent: some records expected MongoDB
`ObjectId` values while the backend generated string IDs. All reference fields
now use strings. `src/database/initialize.py` refreshes validators on existing
collections with `collMod`. For the collections with updated input bounds,
initialization checks existing documents against the target schema and reports
violations before changing validators. Review and reconcile violations before
rerunning it.

### Backfill expense shares on existing databases

`expense_shares` stores one BSON `long` allocation per selected participant,
keyed by `(expense_id, participant_id)`. Expense create, edit and delete write
the expense, shares and obligations in the same transaction. Expense amounts
are capped at 1,000,000,000 VND per expense.

For an existing MongoDB database, pause expense writes, then run these commands
from the repository root against the intended database:

```sh
python -m src.database.migrate_expense_shares
python src/database/initialize.py
python -m src.database.migrate_expense_shares --apply
python -m src.database.migrate_expense_shares
```

The first and final commands are read-only. Resolve reported anomalies before
applying. The backfill copies recorded obligation amounts, derives the payer's
allocation only when the payer participated, and preserves locks and repayment
history. The final command should report zero missing shares. Deploy the backend
that reads `shares` before resuming writes; prevent old writers from modifying
backfilled expenses. For an empty database, only initialization is needed.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | local development value | Signs session tokens; set this outside local development |
| `SESSION_MAX_AGE_SECONDS` | `604800` (7 days) | Session lifetime |
| `MONGO_URI` / `MONGODB_URI` | unset | MongoDB connection string; required unless explicitly using the memory store |
| `MONGO_DB_NAME` | `splitnest` | Database name for MongoDB |
| `GROUP_INVITATION_DURATION_DAYS` | `7` | Validity period of a newly created group invitation |
| `GROUP_MAX_MEMBER` | `50` | Active member capacity stored at creation and enforced on invitation joins (`409 conflict` when full) |
| `PUBLIC_APP_URL` | `http://localhost:5173` | Base URL used to build invitation join links |
| `USER_STORE` | unset | Set to `memory` only for temporary, non-persistent local data |
| `SEED_DEMO_USER` | `true` | Create the sample account when it is missing |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed browser origins |

During local development the Vite server proxies `/api` to
`http://127.0.0.1:5000`, so the frontend can use relative API URLs.
