# SplitNest API

> Status: partial. Routes marked **planned** are not implemented.
> Base URL: `/api` (health at `/health`)
> Auth: `Authorization: Bearer <token>`

## Shared conventions

### Authentication

Protected routes require a bearer token returned by registration or sign-in:

```http
Authorization: Bearer <token>
```

Missing, invalid, or expired tokens return `401 unauthorized`.

### Error shape

```json
{
  "error": {
    "code": "validation_error",
    "message": "Please correct the highlighted fields.",
    "fields": {
      "name": "Enter a group name."
    }
  }
}
```

`fields` is present for validation errors.

### Error catalog

| Status | Code | Meaning |
| --- | --- | --- |
| 400 | `invalid_request` | Body is missing or not a JSON object |
| 400 | `validation_error` | One or more fields failed validation |
| 401 | `unauthorized` | Missing, invalid, or expired token |
| 401 | `invalid_credentials` | Wrong email or password |
| 403 | `forbidden` | Authenticated but not allowed |
| 404 | `not_found` | Resource does not exist or is hidden |
| 409 | `email_taken` | Email already registered |
| 409 | `conflict` | Duplicate or conflicting state |
| 405 | `method_not_allowed` | Wrong HTTP method |
| 503 | `database_unavailable` | MongoDB unavailable |

### IDs, money, and privacy

- IDs are application strings such as `usr_...`, `grp_...`, and `mem_...`.
- Money is whole VND integers only.
- Responses never include passwords or password hashes. Only successful
  registration and login return a session token.
- Bank details are returned only to the caller through `GET /api/users/me`
  and their own bank-detail update or deletion responses. Auth routes omit them.
- Group, invitation, expense, and member-list responses never include bank
  details.

### Status legend

- **implemented** — code and tests exist.
- **partial** — some behaviour exists, but not all documented behaviour.
- **planned** — no working route yet.

## Route matrix

| Route | Status | FR | UC | BR | NFR |
| --- | --- | --- | --- | --- | --- |
| GET /health | implemented | — | — | — | NFR-07 |
| POST /api/auth/register | implemented | FR-01, FR-02 | UC-01 | BR-01 | NFR-03, NFR-04 |
| POST /api/auth/login | implemented | FR-03, FR-04 | UC-02 | — | NFR-03, NFR-04 |
| POST /api/auth/logout | implemented | FR-07, FR-08 | UC-03 | — | NFR-02, NFR-04, NFR-07 |
| GET /api/auth/me | implemented | FR-03 | UC-02 | — | NFR-02 |
| GET /api/users/me | implemented | FR-03 | UC-02 | — | NFR-02 |
| PUT / PATCH /api/users/me/bank-details | implemented | FR-05, FR-06 | UC-04 | BR-15 | NFR-02, NFR-12 |
| DELETE /api/users/me/bank-details | implemented | FR-05, FR-06 | UC-04 | BR-15 | NFR-02, NFR-12 |
| POST /api/groups | implemented | FR-09, FR-10 | UC-05 | BR-03, BR-04 | NFR-02, NFR-07 |
| GET /api/groups/:groupId/invitation | implemented | FR-11, FR-12 | UC-06 | BR-04 | NFR-02, NFR-12 |
| GET /api/invitations/:joinCode | implemented | FR-13, FR-14 | UC-07 | BR-03 | NFR-02, NFR-12 |
| POST /api/invitations/:joinCode/join | implemented | FR-13, FR-14, FR-17, FR-47 | UC-07 | BR-03 | NFR-02, NFR-07 |
| GET /api/groups/:groupId/members | implemented | FR-15, FR-16 | UC-08 | BR-04 | NFR-01, NFR-02, NFR-12 |
| POST /api/groups/:groupId/expenses | implemented | FR-18 – FR-24 | UC-09 | BR-05 – BR-07 | NFR-05 |
| GET /api/groups/:groupId/expenses | implemented | FR-25 | UC-10 | BR-04 | NFR-02 |
| GET /api/groups/:groupId/expenses/:expenseId | implemented | FR-25 | UC-10 | BR-04 | NFR-02 |
| PUT /api/groups/:groupId/expenses/:expenseId | implemented | FR-26, FR-27 | UC-11 | BR-08 | NFR-05 |
| DELETE /api/groups/:groupId/expenses/:expenseId | implemented | FR-26, FR-27, FR-28 | UC-11 | BR-08 | NFR-05 |
| GET /api/groups/:groupId/debts | implemented | FR-29, FR-30, FR-39 | UC-12 | BR-04, BR-09, BR-11–BR-14 | NFR-01, NFR-02, NFR-12 |
| POST /api/groups/:groupId/debts/:obligationId/repayment-reports | implemented | FR-31, FR-32, FR-36, FR-38 | UC-13 | BR-02, BR-04, BR-08, BR-10, BR-11, BR-13 | NFR-02, NFR-06, NFR-07 |
| POST /api/groups/:groupId/repayment-reports/:reportId/confirm | implemented | FR-33, FR-35, FR-37, FR-39 | UC-14 | BR-04, BR-12–BR-14 | NFR-02, NFR-06, NFR-07 |
| POST /api/groups/:groupId/repayment-reports/:reportId/reject | implemented | FR-34, FR-35, FR-37, FR-39 | UC-14 | BR-04, BR-12–BR-14 | NFR-02, NFR-06, NFR-07 |
| History and VietQR routes | planned | FR-44, FR-48, FR-49 | UC-17 | BR-16 | NFR-12 |

## Health

### GET /health

**Status:** implemented  
**Traceability:** NFR-07

Report service health and the active storage type.

**Auth:** not required

**Success — 200**

```json
{
  "status": "ok",
  "storage": "memory"
}
```

`storage` is `memory` for the in-memory store and `mongodb` when MongoDB is
configured.

## Account API

### POST /api/auth/register

**Status:** implemented  
**Traceability:** FR-01, FR-02, UC-01, BR-01, NFR-03, NFR-04

Create an account and return a session token.

`displayName` must be 2–100 characters after trimming. Normalized `email` is
limited to 254 characters. `password` must be 6–128 characters and is not trimmed.

**Auth:** not required

**Request**

```json
{
  "displayName": "Minh",
  "email": "minh@example.com",
  "password": "password123"
}
```

**Success — 201**

```json
{
  "token": "<signed token>",
  "user": {
    "id": "usr_...",
    "displayName": "Minh",
    "email": "minh@example.com",
    "memberSince": "2026-11-21"
  }
}
```

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 400 | `validation_error` | Invalid display name, email, or password |
| 409 | `email_taken` | Email already registered |

**Privacy:** The response never includes the password or its hash.

### POST /api/auth/login

**Status:** implemented  
**Traceability:** FR-03, FR-04, UC-02, NFR-03, NFR-04

Sign in with email and password.

**Auth:** not required

**Request**

```json
{
  "email": "minh@example.com",
  "password": "password123"
}
```

**Success — 200**

```json
{
  "token": "<signed token>",
  "user": {
    "id": "usr_...",
    "displayName": "Minh",
    "email": "minh@example.com",
    "memberSince": "2026-11-21"
  }
}
```

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 400 | `validation_error` | Missing or malformed email or password |
| 401 | `invalid_credentials` | Wrong email or password |

### POST /api/auth/logout

**Status:** implemented  
**Traceability:** FR-07, FR-08, UC-03, NFR-02, NFR-04, NFR-07

End the current session by invalidating the token.

**Auth:** required

**Success — 200**

```json
{
  "status": "ok"
}
```

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 401 | `unauthorized` | Missing or invalid token |

### GET /api/auth/me

**Status:** implemented  
**Traceability:** FR-03, UC-02, NFR-02

Return the signed-in account identity for session restoration.

**Auth:** required

**Success — 200**

```json
{
  "user": {
    "id": "usr_...",
    "displayName": "Minh",
    "email": "minh@example.com",
    "memberSince": "2026-11-21"
  }
}
```

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 401 | `unauthorized` | Missing or invalid token |

**Privacy:** This endpoint does not return bank details or a token.

### GET /api/users/me

**Status:** implemented  
**Traceability:** FR-03, UC-02, NFR-02

Return the caller's own profile, including their saved bank details (UC-04, NFR-12).

**Auth:** required

**Success — 200** — `{ "user": ... }`, with the identity fields from
`GET /api/auth/me` plus the flat `bankName`, `accountNumber`, and `accountHolder`
fields. Each is `null` when no bank details are saved.

**Errors:** `401 unauthorized` for a missing or invalid token.

### PUT / PATCH /api/users/me/bank-details

**Status:** implemented  
**Traceability:** FR-05, FR-06, UC-04, BR-15, NFR-02, NFR-12

Save or replace the caller's bank details.

**Auth:** required

**Request**

```json
{
  "bankName": "Example Bank",
  "accountNumber": "0000000000",
  "accountHolder": "EXAMPLE HOLDER"
}
```

Field rules: `bankName` 1–100 characters, `accountNumber` 4–40 characters,
`accountHolder` 2–100 characters.

**Success — 200**

```json
{
  "user": {
    "id": "usr_...",
    "displayName": "Minh",
    "email": "minh@example.com",
    "memberSince": "2026-11-21",
    "bankName": "Example Bank",
    "accountNumber": "0000000000",
    "accountHolder": "EXAMPLE HOLDER"
  }
}
```

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 400 | `validation_error` | Invalid bank field |
| 401 | `unauthorized` | Missing or invalid token |

**Privacy:** Only the account owner can read or change these details through
this route.

### DELETE /api/users/me/bank-details

**Status:** implemented  
**Traceability:** FR-05, FR-06, UC-04, BR-15, NFR-02, NFR-12

Remove the caller's saved bank details.

**Auth:** required

**Success — 200**

```json
{
  "user": {
    "id": "usr_...",
    "displayName": "Minh",
    "email": "minh@example.com",
    "memberSince": "2026-11-21",
    "bankName": null,
    "accountNumber": null,
    "accountHolder": null
  }
}
```

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 401 | `unauthorized` | Missing or invalid token |

## Group API

### POST /api/groups

**Status:** implemented  
**Traceability:** FR-09, FR-10, UC-05, BR-03, BR-04, NFR-02, NFR-07, NFR-08

Create a private group. The creator becomes the active organizer, and an
invitation is created in the same operation.

**Auth:** required

**Request**

```json
{
  "name": "Da Lat trip 2026",
  "description": "A long weekend with shared food and coffee."
}
```

Field rules: `name` 2–100 characters, `description` up to 200 characters
(optional).

**Success — 201**

```json
{
  "group": {
    "id": "grp_...",
    "name": "Da Lat trip 2026",
    "description": "A long weekend with shared food and coffee.",
    "creatorId": "usr_...",
    "maxMember": 50,
    "createdAt": "2026-11-24T10:00:00+00:00",
    "memberIds": ["usr_..."],
    "invitation": {
      "joinCode": "4f2c9a1b7d",
      "durationDays": 7,
      "createdAt": "2026-11-24T10:00:00+00:00",
      "expiresAt": "2026-12-01T10:00:00+00:00"
    }
  }
}
```

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 400 | `validation_error` | Missing or invalid name/description |
| 401 | `unauthorized` | Missing or invalid token |

**Privacy:** No member bank details are returned.

### GET /api/groups/:groupId/invitation

**Status:** implemented  
**Traceability:** FR-11, FR-12, UC-06, BR-04, NFR-02, NFR-04, NFR-07

Return the group invitation as a join code and join link. Only the active
organizer may call this route.

**Auth:** required (active organizer)

**Success — 200**

```json
{
  "invitation": {
    "groupId": "grp_...",
    "joinCode": "4f2c9a1b7d",
    "joinLink": "http://localhost:5173/join/4f2c9a1b7d",
    "durationDays": 7,
    "createdAt": "2026-11-24T10:00:00+00:00",
    "expiresAt": "2026-12-01T10:00:00+00:00",
    "isExpired": false
  }
}
```

`joinLink` is built from the `PUBLIC_APP_URL` configuration. The client can
encode it as a QR code.

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 401 | `unauthorized` | Missing or invalid token |
| 403 | `forbidden` | Caller is not an active organizer |
| 404 | `not_found` | Group or invitation does not exist |

**Privacy:** No member emails, bank details, expenses, or debts are returned.

### GET /api/invitations/:joinCode

**Status:** implemented  
**Traceability:** FR-13, FR-14, UC-07, BR-03, NFR-02, NFR-04, NFR-07

Preview a group before joining. Any signed-in user may preview a valid
invitation.

**Auth:** required

**Success — 200**

```json
{
  "invitation": {
    "joinCode": "4f2c9a1b7d",
    "groupId": "grp_...",
    "createdAt": "2026-11-24T10:00:00+00:00",
    "expiresAt": "2026-12-01T10:00:00+00:00"
  },
  "group": {
    "id": "grp_...",
    "name": "Da Lat trip 2026",
    "description": "A long weekend",
    "creatorId": "usr_...",
    "memberCount": 3
  },
  "alreadyMember": false,
  "myRole": null
}
```

`alreadyMember` is `true` and `myRole` is `Organizer` or `Member` when the caller
already has an active membership.

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 401 | `unauthorized` | Missing or invalid token |
| 404 | `not_found` | Unknown or expired join code |

**Privacy:** The preview returns limited group information only. Unknown and
expired codes both return `404` without group data.

### POST /api/invitations/:joinCode/join

**Status:** implemented  
**Traceability:** FR-13, FR-14, FR-17, FR-47, UC-07, BR-03, NFR-02, NFR-07

Join a group through a valid invitation. No request body is required.

**Auth:** required

**Success — 201** (new membership)

```json
{
  "group": {
    "id": "grp_...",
    "name": "Da Lat trip 2026",
    "description": "A long weekend",
    "creatorId": "usr_...",
    "memberCount": 4
  },
  "membership": {
    "id": "mem_...",
    "groupId": "grp_...",
    "userId": "usr_...",
    "role": "Member",
    "status": "Active",
    "joinedAt": "2026-11-25T09:00:00+00:00"
  },
  "alreadyMember": false
}
```

**Success — 200** (already an active member)

Returns the existing membership with `alreadyMember: true`. No duplicate
membership is created.

A former member whose old membership is `Left` or `Removed` receives a new
`Active` membership if capacity is available, while the old record is preserved.

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 401 | `unauthorized` | Missing or invalid token |
| 404 | `not_found` | Unknown or expired join code; no membership is created |
| 409 | `conflict` | The active member count has reached `maxMember`; existing active members still get `200` |

**Privacy:** No bank details are returned.

### GET /api/groups/:groupId/members

**Status:** implemented  
**Traceability:** FR-15, FR-16, UC-08, BR-04, NFR-01, NFR-02, NFR-12

List the active members of a group. Only active members of the group may call
this route.

**Auth:** required (active group member)

**Success — 200**

```json
{
  "members": [
    {
      "membershipId": "mem_...",
      "userId": "usr_...",
      "displayName": "Minh",
      "email": "minh@example.com",
      "role": "Organizer",
      "status": "Active",
      "joinedAt": "2026-11-24T10:00:00+00:00"
    }
  ]
}
```

Members are ordered organizer first, then by join time, then membership ID.
Only `Active` memberships are returned.

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 401 | `unauthorized` | Missing or invalid token |
| 403 | `forbidden` | Caller is not an active member |
| 404 | `not_found` | Unknown group |

**Privacy:** Emails are included for the member list, but bank details,
password hashes, and tokens are never returned.

## Expense API

All expense routes require an active membership in the group in the path.
Protected routes expect `Authorization: Bearer <token>`.

Money is whole VND. Shares are computed by equal split: each participant gets
`floor(amount / n)`, and the remainder is handed out one đồng at a time in
fixed member-ID order (FR-21). A share is stored for each selected participant,
including the payer if selected and any share of `0`. Each non-payer participant
gets one repayment obligation for that amount. `shares` is server-owned and
returned in participant-ID order.

**Obligation status values in responses:** `unpaid`, `pending`, and `paid`
(MongoDB: `Outstanding`, `Pending Confirmation`, and `Confirmed`). The first
repayment report locks the expense against edits and deletion, even if rejected.

**Field rules (create):** `description` required, 1–255 Unicode code points
after trimming; `amount` required, JSON integer from 1 to 1,000,000,000 VND
(booleans, strings and floating-point numbers are rejected);
`date` required, `YYYY-MM-DD`; `paidBy` required, an active group member;
`participantIds` required, with at least one active group member other than the payer.

**Field rules (edit):** the same rules apply to any field sent. Omitted fields
keep their current value. Shares and obligations are recalculated and replaced
together after every edit.

### POST /api/groups/:groupId/expenses

**Status:** implemented

**Traceability:** FR-18, FR-19, FR-20, FR-21, FR-22, FR-23, FR-24, UC-09, BR-05, BR-06, BR-07, NFR-05

Record a shared expense, its shares, and its repayment obligations atomically.

**Auth:** required (active group member)

**Request**

```json
{
  "description": "Dinner at Bánh Xèo 46A",
  "amount": 150000,
  "date": "2026-10-25",
  "paidBy": "usr_a",
  "participantIds": ["usr_a", "usr_b"]
}
```

**Success — 201**

```json
{
  "expense": {
    "id": "exp_...",
    "groupId": "grp_...",
    "description": "Dinner at Bánh Xèo 46A",
    "amount": 150000,
    "date": "2026-10-25",
    "paidBy": "usr_a",
    "participantIds": ["usr_a", "usr_b"],
    "createdBy": "usr_...",
    "createdAt": "2026-10-25T19:42:00+00:00",
    "locked": false,
    "shares": [
      {"participantId": "usr_a", "amount": 75000},
      {"participantId": "usr_b", "amount": 75000}
    ],
    "obligations": [
      {
        "id": "obg_...",
        "expenseId": "exp_...",
        "debtorId": "usr_b",
        "creditorId": "usr_a",
        "amount": 75000,
        "status": "unpaid",
        "createdAt": "2026-10-25T19:42:00+00:00"
      }
    ]
  }
}
```

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 400 | `invalid_request` | Body is not a JSON object |
| 400 | `validation_error` | Field rules fail; `fields` names each one |
| 401 | `unauthorized` | Missing or invalid token |
| 403 | `forbidden` | Caller is not an active member of the group |
| 404 | `not_found` | Group does not exist |

**Privacy:** No bank details, emails, or hashes are returned.

### GET /api/groups/:groupId/expenses

**Status:** implemented  
**Traceability:** FR-25, UC-10, BR-04, NFR-02

List the expenses of a group, newest first. Each item includes stored `shares`
and omits `obligations`; use the detail route for them.

**Auth:** required (active group member)

**Success — 200**

```json
{
  "expenses": [
    {
      "id": "exp_...",
      "groupId": "grp_...",
      "description": "Dinner at Bánh Xèo 46A",
      "amount": 150000,
      "date": "2026-10-25",
      "paidBy": "usr_a",
      "participantIds": ["usr_a", "usr_b"],
      "createdBy": "usr_...",
      "createdAt": "2026-10-25T19:42:00+00:00",
      "locked": false,
      "shares": [
        {"participantId": "usr_a", "amount": 75000},
        {"participantId": "usr_b", "amount": 75000}
      ]
    }
  ]
}
```

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 401 | `unauthorized` | Missing or invalid token |
| 403 | `forbidden` | Caller is not an active member |
| 404 | `not_found` | Group does not exist |

### GET /api/groups/:groupId/expenses/:expenseId

**Status:** implemented  
**Traceability:** FR-25, UC-10, BR-04, NFR-02

View one expense with its stored shares and obligations. An expense that belongs to another
group is reported as `not_found`.

**Auth:** required (active group member)

**Success — 200:** same shape as the `expense` object in the create response.

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 401 | `unauthorized` | Missing or invalid token |
| 403 | `forbidden` | Caller is not an active member |
| 404 | `not_found` | Group or expense does not exist |

### PUT /api/groups/:groupId/expenses/:expenseId

**Status:** implemented

**Traceability:** FR-26, FR-27, UC-11, BR-08, NFR-05

Edit an expense. Send only the fields to change. Shares and obligations are
recalculated.

**Auth:** required (active group member and the creator of the expense)

**Request** (any subset of the create fields)

```json
{
  "description": "Dinner at Bánh Xèo 46A (corrected)",
  "amount": 200000
}
```

**Success — 200:** `{"expense": {...}}` with the updated expense and its
recalculated `shares` and `obligations`.

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 400 | `invalid_request` | Body is not a JSON object |
| 400 | `validation_error` | Field rules fail |
| 401 | `unauthorized` | Missing or invalid token |
| 403 | `forbidden` | Caller is not an active member, or is not the creator |
| 404 | `not_found` | Group or expense does not exist |
| 409 | `conflict` | An expense has a repayment report or is locked |

### DELETE /api/groups/:groupId/expenses/:expenseId

**Status:** implemented

**Traceability:** FR-26, FR-27, FR-28, UC-11, BR-08, NFR-05

Delete an expense, its shares, and its obligations atomically.

**Auth:** required (active group member and the creator of the expense)

**Success — 204:** no body.

**Errors**

| Status | Code | When |
| --- | --- | --- |
| 401 | `unauthorized` | Missing or invalid token |
| 403 | `forbidden` | Caller is not an active member, or is not the creator |
| 404 | `not_found` | Group or expense does not exist |
| 409 | `conflict` | An expense has a repayment report or is locked |

Partial expense updates validate the resulting payer and participant list together.
## Debt and repayment API

All routes require a bearer token and active membership in the path group.
No bank details, payment references, or account profile fields are returned.

### GET /api/groups/:groupId/debts

**Success — 200:** `debts` contains each obligation involving the caller, with
`id`, `groupId`, `expenseId`, `debtorId`, `creditorId`, `amount` (whole VND),
`status`, `createdAt`, and `latestReport`. `latestReport` is `null` or an object
with `id`, `status`, `createdAt`, and `decidedAt`. For a pending obligation it
is the actual pending report; otherwise, it is the latest report by creation
time and ID. `summary` contains `youOwe`, `owedToYou`, and `pendingCount`.

```json
{
  "debts": [{
    "id": "obg_…", "groupId": "grp_…", "expenseId": "exp_…",
    "debtorId": "usr_debtor", "creditorId": "usr_creditor", "amount": 75000,
    "status": "unpaid", "createdAt": "2026-10-25T19:42:00+00:00",
    "latestReport": null
  }],
  "summary": {"youOwe": 75000, "owedToYou": 0, "pendingCount": 0}
}
```

Pending debts still count toward monetary totals. Paid rows remain visible but
do not count toward totals. Opposing obligations are not offset. Zero-VND
obligations are listed and reportable. If no obligations involve the caller,
the list is empty and all summary values are zero.

### POST /api/groups/:groupId/debts/:obligationId/repayment-reports

Only the active debtor can report an `unpaid` obligation. Send **zero body
bytes**; `{}` and all other nonempty payloads return `400 validation_error`.
The full amount is taken from storage. Success is `201` with `{ "report": …,
"debt": … }`; the report and debt are both `pending` and the expense is locked.

### POST /api/groups/:groupId/repayment-reports/:reportId/confirm

Only the active creditor can confirm the specific pending report. Success is
`200` with the updated report (`confirmed`) and debt (`paid`). The next debt
read excludes that amount from outstanding totals.

### POST /api/groups/:groupId/repayment-reports/:reportId/reject

Only the active creditor can reject the specific pending report. Success is
`200` with the updated report (`rejected`) and debt (`unpaid`). The expense
remains locked and the debtor can submit a new report. No reason is stored.

All three write responses use the debt fields from the list response and a
`report` object with `id`, `groupId`, `expenseId`, `debtorId`, `creditorId`,
`amount`, `status`, `createdAt`, and `decidedAt` (`null` until decided).
Report status is `pending`, `confirmed`, or `rejected` (MongoDB: `Pending`,
`Confirmed`, or `Rejected`). Status transitions and expense locking are atomic.

| Status | Code | When |
| --- | --- | --- |
| 400 | `validation_error` | Nonempty report request body |
| 401 | `unauthorized` | Missing or invalid token |
| 403 | `forbidden` | Caller is not an active member or not the required debtor/creditor |
| 404 | `not_found` | Group or resource is missing, or the resource belongs to another group |
| 409 | `conflict` | Duplicate report, settled debt, or stale repayment decision |
| 503 | `database_unavailable` | Database operation failed |

## Planned routes

The following areas are documented in PA2/PA3 but are not implemented yet.

| Area | Planned routes | Status |
| --- | --- | --- |
| History | View confirmed debts and past expenses | planned |
| VietQR | Generate a payment QR for an outstanding obligation | planned |
| Membership admin | Leave group, remove member | planned |

## Known gaps

- API-backed groups use server debts and repayment actions; local demo groups
  remain separate. No VietQR payment-info endpoint or rejection reason is available.
- MongoDB persists users, groups, memberships, invitations, expenses, expense
  shares, repayment obligations, and reports. Existing databases need the
  [expense-share backfill](../../src/backend/README.md#backfill-expense-shares-on-existing-databases).
- No invitation regeneration or revocation route is defined.
