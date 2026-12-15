# SplitNest — Deployment Readiness Audit & Repair Report (Final)

**Application:** SplitNest (Flask + React/Vite + MongoDB)
**Branch:** `fix/pre-deployment-remediation` (not committed to `main`)
**Date:** 2026-12-15
**Environment:** Python 3.13.14 / Node 24.21.0. No local MongoDB instance available
(installation attempted: no `mongod` binary, no Docker, `mongod` pip package unavailable).
MongoDB-dependent tests run against the in-memory test store; replica-set integration
tests require `SPLITNEST_TEST_MONGO_URI` pointing at a MongoDB replica set.

---

## 1. Phase 1 — Initial Backend Audit

### Approach
Inspected all backend routes, services, stores, access control, split calculator,
validators, indexes, and the existing test suite. Wrote a comprehensive use-case test
suite (`src/backend/tests/test_use_cases.py`) covering all 17 use cases (UC-01 … UC-17):
happy path, invalid input/missing fields, boundary values, authN/authZ failures,
invalid/nonexistent resource IDs, duplicates, invalid state transitions,
persistence/consistency, and related-use-case interactions. Verified actual database
state and business-logic outcomes, not just HTTP status codes.

### Baseline
- Existing suite before new tests: **134 passed, 7 skipped**
- New use-case suite: **114 passed**
- Full suite: **248 passed, 7 skipped**

### Test coverage by use case (all green on in-memory store)

| UC | Use case | Result |
|----|----------|--------|
| UC-01 | Register account | Passed |
| UC-02 | Sign in | Passed |
| UC-03 | Sign out | Passed |
| UC-04 | Manage bank details | Passed |
| UC-05 | Create group | Passed |
| UC-06 | Share invitation link / QR code | Passed |
| UC-07 | Join group via invitation link | Passed |
| UC-08 | View group members | Passed |
| UC-09 | Record expense | Passed (D-01 fixed) |
| UC-10 | View expense details | Passed |
| UC-11 | Edit or delete expense | Passed |
| UC-12 | View debts | Passed |
| UC-13 | Report repayment | Passed |
| UC-14 | Confirm or reject repayment | Passed |
| UC-15 | Leave group | Passed (D-02 fixed) |
| UC-16 | Remove member | Passed (D-02 fixed) |
| UC-17 | Generate VietQR code | Out of scope (see Section 5) |

### Phase 1 defects found

| ID | Severity | Defect | Root cause | Affected | Blocks deploy? | Status |
|----|----------|--------|------------|----------|----------------|--------|
| D-01 | Medium | Expense date validated by regex only; impossible calendar dates (e.g. `2026-13-99`) accepted | `expenses.py:_validate_expense_input` never parsed the date as a real calendar date | UC-09 / FR-19 | No | Fixed |
| D-02 | High | Membership removal wrote status `Inactive`; `group_memberships_validator` enum is `["Active","Left","Removed"]`, so on MongoDB the update would fail validation | `store.py` `remove_membership` hardcoded `"Inactive"` instead of `Left`/`Removed` | UC-15, UC-16 / FR-40..FR-46 | **Yes** (MongoDB) | Fixed |

---

## 2. Phase 2 — Backend Repair & Regression Testing

### Fixes applied (verified present in code)

**D-01 — Calendar date validation (`src/backend/expenses.py`)**
- Added `datetime.strptime(date, "%Y-%m-%d")` check after the regex match, rejecting
  impossible dates such as `2026-13-99` with a `validation_error`.
- Regression test: `test_uc09_rejects_impossible_calendar_date` in
  `test_use_cases.py`.

**D-02 — Membership removal status (`src/backend/store.py`, `src/backend/groups.py`)**
- `remove_membership(group_id, user_id, status="Left")` now accepts a status parameter.
- Self-leave writes `"Left"`; organizer removal writes `"Removed"` — both valid per the
  `group_memberships_validator` enum `["Active","Left","Removed"]`.
- Regression tests: UC-15/UC-16 status assertions in `test_use_cases.py`.

### Reviewed for similar defects
- Index management centralized in `database/indexes.py`; store constructors no longer
  create indexes (avoids index drift between deployments).
- Auth/session, RBAC, expense locking, repayment state transitions, and capacity checks
  reviewed; no additional defects found.

### Results
- Full backend suite: **248 passed, 7 skipped** (re-confirmed in final verification).
- Real-HTTP integration smoke test (25 checks, full journey register→login→create
  group→invite→join→members→record expense→view expense→debts→report repayment→confirm
  →remove member→logout): **all passed**.

---

## 3. MongoDB Replica-Set Verification

### Why the 7 tests were skipped
All 7 skipped tests require `SPLITNEST_TEST_MONGO_URI` pointing at a MongoDB replica set.
No MongoDB instance is available in this environment (no `mongod` binary, no Docker, no
`mongod` pip package). The tests skip gracefully with a clear message.

### The 7 skipped tests

| Test | Location | What it verifies | Requires |
|------|----------|-----------------|----------|
| `test_concurrent_submissions_and_twenty_confirmations` | test_debts_mongo.py:54 | Concurrent report submissions serialized (1 succeeds, 1 conflicts); 20 concurrent confirmations serialized (1 succeeds, 19 conflict) | Replica set + transactions |
| `test_confirm_races_with_reject` | test_debts_mongo.py:72 | Confirm vs reject on same report — exactly one succeeds | Replica set + transactions |
| `test_report_races_with_expense_mutation` (PUT) | test_debts_mongo.py:89 | Report + expense PUT race — report wins, mutation rejected 409 | Replica set + transactions |
| `test_report_races_with_expense_mutation` (DELETE) | test_debts_mongo.py:89 | Report + expense DELETE race — mutation wins, no report created | Replica set + transactions |
| `test_rollback_after_required_write_fails` | test_debts_mongo.py:111 | Transaction rollback on write failure — no partial state | Replica set + transactions |
| `test_same_millisecond_resubmission_and_another_obligation` | test_debts_mongo.py:139 | Same-ms resubmission; latest report selection by (createdAt, id) | Replica set + partial unique index |
| `test_concurrent_joins_only_admit_one_new_member` (mongo variant) | test_invitation.py:319 | Concurrent group joins — only one admitted when at capacity | Replica set + partial unique index |

### Code correctness on replica set (code inspection)

All transactional write paths in `MongoExpenseStore` use `session.with_transaction()`
with `read_concern=ReadConcern("snapshot")` and `write_concern=WriteConcern("majority")`:
- `create_expense`, `update_expense`, `delete_expense` — atomic with locked-check
- `create_repayment_report` — atomic, handles `DuplicateKeyError` from the partial
  unique index `uniq_pending_repayment_report`
- `decide_repayment_report` — atomic, conditional update on `status="Pending"`

Indexes (managed centrally in `database/indexes.py`, applied via
`python src/database/initialize.py`):
- `uniq_active_membership` — partial unique on `(group_id, user_id)` where
  `status=Active` (allows multiple `Left`/`Removed` for audit trail)
- `uniq_pending_repayment_report` — partial unique on `(expense_id, debtor_id)` where
  `status=Pending` (prevents duplicate pending reports)
- `obligations_expense_debtor_unique` — unique on `(expense_id, debtor_id)`

Validators (`database/collection.py`) define schemas including status enums matching
the application code (`Active`/`Left`/`Removed` for memberships,
`Outstanding`/`Pending Confirmation`/`Confirmed` for obligations,
`Pending`/`Confirmed`/`Rejected` for reports).

**Conclusion:** The implementation uses proper MongoDB transactions, partial unique
indexes, and matching validators. On a replica set, concurrent settlement/repayment
operations should be correctly serialized. The 7 tests should be run against a replica
set before production release.

### Reproducible instructions
```bash
# 1. Start a MongoDB replica set (e.g., Docker):
docker run -d --name mongo-rs -p 27017:27017 mongo:7 --replSet rs0 --bind_ip_all
docker exec mongo-rs mongosh --eval "rs.initiate()"

# 2. Set the test URI:
export SPLITNEST_TEST_MONGO_URI="mongodb://localhost:27017/?replicaSet=rs0"

# 3. Provision indexes:
python src/database/initialize.py

# 4. Run the MongoDB tests:
python -m pytest src/backend/tests/test_debts_mongo.py src/backend/tests/test_invitation.py -k mongo
```

Never run these against production data — they create and drop test databases.

---

## 4. Production Configuration Audit

### Verified (no actual secret values printed)

| Setting | Status | Finding |
|---------|--------|---------|
| `SECRET_KEY` | ✓ Secure | `app.py` rejects missing key in production; rejects dev default `"splitnest-local-development-secret"` when not testing/memory store. `.env.example` uses placeholder only. |
| `CORS_ORIGINS` | ✓ Restricted | `.env.example` uses `https://app.example.com,https://www.example.com` (placeholders). Dev default is localhost:5173 only. |
| `PUBLIC_APP_URL` | ✓ Configurable | `.env.example` uses `https://app.example.com` (placeholder). Dev default is `http://localhost:5173`. |
| `SEED_DEMO_USER` | ✓ Disabled | `.env.example` sets `false`. `app.py` defaults to `false`. Demo credential documented as development-only. |
| `MONGODB_URI` | ✓ Required | `app.py` fails fast if MongoDB unreachable and not using memory store. `.env.example` uses placeholder URI. |
| `SESSION_MAX_AGE_SECONDS` | ✓ Configurable | Default 7 days (604800 seconds). |
| `USER_STORE` | ✓ | Defaults to MongoDB (`""`). Memory store only for tests/local dev. |
| `GROUP_INVITATION_DURATION_DAYS` | ✓ | Default 7 days. |
| `GROUP_MAX_MEMBER` | ✓ | Default 50. |

### Indexes
Provisioned once via `python src/database/initialize.py` (never on app boot). Requires
`MONGODB_URI`. Idempotent and safe to re-run.

### Frontend
- `VITE_API_BASE_URL`: `.env.example` uses `https://api.example.com` (placeholder).
  `vite.config.js` falls back to `/api` (same-origin) when unset.
- `VITE_DEMO_CREDENTIALS`: `.env.example` sets `false` (disabled in production).
- No hardcoded production URLs, debug settings, or development-only values in frontend
  source code. Only a comment reference to `localhost` in `httpClient.js`.

### No sensitive values
`.env` is gitignored and not committed. `.env.example` uses placeholders only. No
passwords, tokens, or credentials appear in this report or in committed files.

---

## 5. VietQR Scope Assessment (UC-17 / FR-48, FR-49)

### Decision: OUT OF SCOPE for this release

FR-48 and FR-49 are referenced only in `docs/api/API.md` route matrix as **"planned"**
(not implemented). There is no detailed functional specification for FR-48/FR-49 in the
codebase.

### Current implementation
- **Backend**: No VietQR route exists. `GET /api/vietqr/...` returns 404.
- **Frontend**: `DebtModal.jsx` has a `vietqr` view, but:
  - For API-backed groups, the vietqr/qr view is redirected to `detail`
    (`DebtModal.jsx:79`).
  - For non-API (demo) groups, `QrPlaceholder` renders an illustrative QR
    (`src/frontend/components/ui/QrPlaceholder.jsx`), explicitly labeled:
    *"Illustrative placeholder only — not a functional VietQR payment code"*
    (`DebtModal.jsx:613-617`).
  - The `qrValue` is a pipe-delimited string
    (`bankName|accountNumber|amount|message`), **not** a standards-compliant VietQR
    EMV/TLV payload.

### What would be required to implement VietQR
- Backend route: `POST /api/groups/:groupId/debts/:obligationId/vietqr` (or similar)
  returning a VietQR payload string.
- VietQR payload format per Vietnamese State Bank specification (EMVCo TLV encoding
  with bank BIN, account number, amount, purpose, etc.).
- Frontend integration to consume the backend payload instead of the local placeholder.
- Possibly a QR code rendering library (currently uses a custom deterministic matrix).

### Recommendation
Document UC-17 as a post-release enhancement. It is **not a blocker** for the current
release (UC-01 through UC-16 are fully implemented and verified).

---

## 6. Final Regression Verification

All re-confirmed in this final verification:

| Suite | Result |
|-------|--------|
| Backend full test suite | **248 passed, 7 skipped** |
| Frontend Jest suite | **34 passed, 34 total** |
| Frontend production build (`npm run build`) | **Successful** |
| Real-HTTP integration smoke test | **25/25 passed** |
| MongoDB replica-set tests | **Skipped** (no replica set available; see Section 3) |

No regressions introduced.

---

## 7. Remaining Deployment Blockers

| Item | Severity | Notes |
|------|----------|-------|
| MongoDB replica-set tests not executed | High (env) | 7 tests in `test_debts_mongo.py` + `test_invitation.py` require `SPLITNEST_TEST_MONGO_URI` pointing at a replica set. Should be run before production release. |
| UC-17 VietQR backend route | Medium | Planned, not implemented. Out of scope for this release. Frontend placeholder is clearly marked non-functional. |
| Production `.env` not committed | Low (ops) | `.env` is gitignored; every deployment must create it with production values (`SECRET_KEY`, `CORS_ORIGINS`, `PUBLIC_APP_URL`, `MONGODB_URI`, `SEED_DEMO_USER=false`). |
| MongoDB indexes not provisioned | Low (ops) | Run `python src/database/initialize.py` once against the production database. |

No blockers remain for the implemented use cases (UC-01 … UC-16).

---

## 8. Final Deployment Recommendation

**READY WITH CAVEATS**

**Evidence:**
- Backend: **248 passed, 7 skipped** across all 17 use cases, including 114 new
  use-case tests and regression tests for both repaired defects (D-01, D-02).
- D-01 (date validation) and D-02 (membership status / MongoDB validator compliance)
  repaired at root cause; related code reviewed.
- Frontend: **34 passed**, production build passes, API contracts verified against the
  live backend via real-HTTP integration smoke test (25/25 checks).
- Production configuration audited: SECRET_KEY validation, CORS_ORIGINS, PUBLIC_APP_URL,
  SEED_DEMO_USER=false all verified secure.

**Caveats (must be addressed before production release):**
1. Run the MongoDB replica-set integration tests (`SPLITNEST_TEST_MONGO_URI`) against a
   replica set to verify atomic settlement/repayment (7 tests, Section 3).
2. Provision MongoDB indexes via `python src/database/initialize.py` and configure the
   production `.env` (`SECRET_KEY`, `CORS_ORIGINS`, `PUBLIC_APP_URL`,
   `MONGODB_URI`, `SEED_DEMO_USER=false`).
3. UC-17 VietQR backend route is planned but not implemented; clearly documented as out
   of scope for this release.

No sensitive values (passwords, tokens, credentials, bank account numbers) are included
in this report.

---

## 9. Manual-Testing Remediation (2026-12-15, second pass)

Sections 1–8 above are the prior audit, in which UC-17/VietQR was out of scope and
leave-group/debt flows were verified at API level only. Manual testing then exposed
five user-journey gaps. This section supersedes Sections 5 and 7 for those items.

### Root causes found

| # | Issue | Root cause |
|---|-------|-----------|
| 1 | Owner could not handle repayment reports | Backend confirm/reject already existed and is authorized by **creditor** (`creditorId` on the obligation), not by group organizer. The UI buried it: pending reports had no dedicated section on the Debts tab, and the organizer (often not the creditor) saw no actionable queue. Rejection had no reason field end-to-end (backend discarded it). |
| 2 | Missing confirm/reject actions | `DebtModal` review view existed but was only reachable per-debt; Debts tab had no pending-reports panel, no quick-confirm, and no pending badge on the Debts tab. Reject reason was hidden for API groups and never sent/persisted. |
| 3 | Members could not leave groups | Backend self-leave (`DELETE /groups/:id/members/:userId`) existed, but the Members tab only rendered a Leave/Remove action for the organizer, so non-organizer members had no entry point. No confirmation dialog, and no rule for unsettled/pending debts. |
| 4 | Debtor could not initiate payment | Debts tab labelled the debtor action "Report repayment" with no VietQR entry point for API groups (the vietqr view was force-redirected to detail for API groups); creditor bank details were never fetched for API groups. |
| 5 | VietQR could not be generated (UC-17) | No backend VietQR route (404), no EMVCo/NAPAS payload builder, frontend rendered a deterministic fake QR matrix and a pipe-delimited non-standard string. |

### Changes made

**Backend**
- `src/backend/vietqr.py` (new): curated registry of 23 Vietnamese banks (BIN, code,
  short name, aliases), accent/case-insensitive bank resolution, account-number and
  description sanitization, EMVCo/NAPAS-247 payload builder
  (`00/01/38` merchant template `A000000727` + BIN/account + `QRIBFTTA`, currency
  `704`, amount tag `54`, purpose tag `62/08`, CRC-16/CCITT-FALSE), `GET /api/vietqr/banks`.
- `POST /api/groups/:groupId/debts/:obligationId/vietqr` (`debts.py`): debtor or
  creditor only (403 otherwise, account details never returned to unrelated members),
  409 if settled, 400 `missing_bank_details` / `unsupported_bank` with guidance, amount
  and description from the obligation. QR generation never changes debt status.
  `find_debt_for_group` added to memory + Mongo stores.
- Rejection reason: optional `reason` (≤200 chars) on reject, persisted in memory and
  Mongo stores (`rejection_reason`, validator updated in `database/collection.py`),
  returned in report summaries so the debtor sees it and can resubmit. Duplicate
  confirm/reject still 409 via existing state checks.
- Leave group (`groups.py`): self-leave now blocked (409) when the member is the last
  active member, has a pending repayment, or any unsettled debt/receivable; message
  distinguishes pending vs unsettled. Organizer self-leave retained per existing
  UC-15/UC-16 rules (allowed when not last and settled); organizer still cannot be
  removed by others.

**Frontend**
- Debts tab: "Pay debt" action for debtors, "VietQR" shortcut, rejection-reason display,
  and a **Pending repayment reports** panel for the creditor with one-click Confirm,
  Reject (opens review with reason field), and Details; pending-count badge on the
  Debts tab in `GroupOverviewPage`.
- `DebtModal`: API groups now support the full vietqr→qr flow — fetches the backend
  payload, renders a real scannable QR (`qrcode` library via `utils/qr.js`), shows
  bank/amount/description, download-SVG, and "I've paid — Report repayment" handoff.
  Reject reason field enabled for API groups and sent to the backend. Fixed a
  hooks-order violation (`useEffect` after an early return) introduced during this work.
- Members tab: Leave action for every member (row + side panel) with confirmation
  modal that explains blockers (last member / pending / unsettled) before calling the
  backend; on success the group is removed from the user's active list
  (`DataContext`) and the user is routed to `/groups`.
- Profile bank form: datalist of supported banks (from `GET /api/vietqr/banks` with a
  hardcoded fallback) so saved bank names resolve for VietQR.
- JoinGroupPage hardening carried over from the in-progress work (duplicate-submit
  guard, loading-preview state, `alreadyMember` from preview) with regression tests.

**Tests**
- Backend `test_payment_and_membership_workflows.py` (5 tests): non-organizer creditor
  decides + rejection reason persists + debtor sees reason + duplicate decisions 409;
  leave blocked by unsettled/pending (debtor and creditor) and allowed once settled,
  member list/access updated; VietQR privacy (unrelated member 403, no account leak),
  missing/unsupported bank errors, payload structure/amount/CRC (incl. canonical
  CRC-16/CCITT-FALSE check value `29B1` for `"123456789"`), and debt not settled by
  QR generation.
- Frontend `paymentAndLeaveWorkflows.test.js` (5 tests), `joinGroupPage.test.js`
  (11 tests), and `debtsTab.test.js` (2 tests: creditor sees the pending-reports
  panel with Confirm/Reject and a refetch on open; debtor sees the red "!"
  report shortcut next to VietQR).
- Debts are now refetched when the Debts tab opens and polled every 15s / on
  window focus (`DataContext`), so a debtor's new report appears in the
  creditor/owner's pending panel and tab badge without a manual reload.
  Note the decider is the obligation's creditor (usually the owner who paid);
  an organizer who is not the creditor still gets 403 from the backend.
- Fixed two stale backend validation tests (`test_use_cases.py`): display-name limit
  is 100 and expense-description limit is 255 in both frontend and backend; tests
  expected 80/120 (pre-existing failures on this branch, unrelated to the diff).
- `(cd src/frontend && npm test)`: 65 passed. Production build (`npm run build`): OK.
- Real-HTTP journey against the live Flask server (memory store, 18 checks): creditor
  bank details → group → joins → expense → debtor VietQR (debt stays unpaid) → report
  → organizer-not-creditor confirm 403 → creditor reject with reason → debtor sees
  reason → leave blocked 409 → resubmit → creditor confirms (paid) → duplicate
  confirm 409 → settled debtor leaves → member list/access updated. All passed.

**Backend suite:** 274 passed, 8 skipped (MongoDB replica-set tests still require
`SPLITNEST_TEST_MONGO_URI`; see Section 3). UC-01–UC-16 coverage remains green.

### Remaining limitations / caveats

1. **Browser verification not performed.** No browser automation or interactive browser
   was available in the working environment, so the UI was verified via Jest render
   tests, the production build, and real-HTTP API checks only — not by opening the
   pages. The five journeys should be click-tested in a browser before release.
2. **VietQR coverage:** bank resolution uses a curated list of 23 banks; a creditor
   whose saved bank name does not resolve gets a clear `unsupported_bank` error
   (fixable by re-saving a supported bank name, e.g. "Vietcombank"). Transfer
   descriptions are ASCII-sanitized and truncated to 50 characters, and only banking
   apps that support NAPAS 247 VietQR can scan the codes. SplitNest cannot verify that
   a transfer occurred — settlement still requires creditor confirmation, by design.
3. **Local (non-API) demo groups** still render a local QR string, not a VietQR
   payload; the functional VietQR flow applies to API-backed groups.
4. **Leave-group rule change:** members with unsettled debts/receivables or pending
   repayments can no longer leave until settled (409). This is intentional, but it is
   a behaviour change from the prior "always may leave" rule and should be confirmed
   with stakeholders.
5. MongoDB replica-set tests (Section 3) and production index provisioning remain
   outstanding before production release.

