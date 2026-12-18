# 3. Testing

> **Note:** Insert the 4 screenshots (`[INSERT SCREENSHOT]`) and update `TC-37` once GitHub branch protection on `main` is confirmed.

---

## 3.1 Test Execution Summary

| Level | Planned | Executed | Passed | Failed | Blocked |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Unit** (Backend Pytest + Frontend Jest) | 389 | 381 | 381 | 0 | 8 *(8 MongoDB Atlas tests blocked by DEF-12 / skipped locally)* |
| **Integration** (API & Workflow Suites) | 29 | 29 | 29 | 0 | 0 |
| **System** (Playwright E2E + NFR/Infra) | 10 | 9 | 8 | 1 | 1 *(TC-31 Fail; TC-37 awaiting branch protection)* |
| **Acceptance** (Manual UI / Browser / A11y / Usability) | 4 | 4 | 4 | 0 | 0 |
| **Total (PA4 Matrix: TC-01..TC-37)** | **37** | **36** | **35** | **1** | **1** |

**Exit Criteria Assessment (PA4 Test Plan Section 4.2):**
1. **100% Must-have (F01–F04) test cases executed:** **Met.** All functional automated cases (`TC-01`..`TC-30`) and manual acceptance cases (`TC-28`, `TC-34`–`TC-36`) have been executed and passed.
2. **All business rules (`BR-01`–`BR-14`) verified:** **Met** (`pytest` + `jest` + Playwright suites).
3. **No Critical/High defects open on core payment or data integrity:** **Met.** All Critical/High defects (`DEF-01`, `DEF-03`) are closed; remaining open defects (`DEF-06`–`DEF-13`) are Medium/Low.
4. **Persistence test passes across 20 runs (`NFR-07` / `TC-33`):** **Met.** Verified 20/20 consecutive reads on deployed Render backend + MongoDB Atlas via `scripts/verify_nfr_pa5.py`.

---

## 3.2 Test Case Results

| Test Case | Actual Result | Status | Defect ID |
| :--- | :--- | :---: | :---: |
| **TC-01** | Registered user with optional bank details; password stored as bcrypt hash. | Pass | — |
| **TC-02** | Duplicate email rejected (HTTP 409); invalid password length rejected (HTTP 400). *(Numeric-only >= 6 chars accepted.)* | Pass | DEF-10 |
| **TC-03** | Valid credentials issue token and redirect to `/groups`; invalid password rejected (HTTP 401). | Pass | — |
| **TC-04** | Bank details viewed/updated without external verification. *(Format validation gap logged.)* | Pass | DEF-02, DEF-09 |
| **TC-05** | Sign-out invalidates session token and blocks protected routes (HTTP 401). | Pass | — |
| **TC-06** | Group created with creator as organizer and valid invitation link generated. | Pass | — |
| **TC-07** | Organizer retrieves invitation link/QR; non-organizers and outsiders denied (HTTP 403). | Pass | DEF-06 |
| **TC-08** | Valid invite token joins user to group; duplicate join rejected. | Pass | DEF-07 |
| **TC-09** | Expired/invalid invite tokens and unauthenticated joins rejected. | Pass | — |
| **TC-10** | Members view member list without exposing bank details; outsiders denied (HTTP 403). | Pass | — |
| **TC-11** | Equal split BVA (e.g., 100,000 VND / 3 = 33,334 + 33,333 + 33,333) sums exactly. | Pass | DEF-11 |
| **TC-12** | Expense creation generates exact pairwise debt obligations. | Pass | — |
| **TC-13** | Non-positive, non-integer amounts and non-member participants rejected (HTTP 400). | Pass | — |
| **TC-14** | Group members view full expense details and participant breakdown. | Pass | — |
| **TC-15** | Creator edits/deletes unlocked expense; debts recalculate accurately. | Pass | — |
| **TC-16** | Expense is locked against edit/delete once repayment is reported. | Pass | — |
| **TC-17** | Pairwise net debt summary accurately reflects outstanding balances. | Pass | — |
| **TC-18** | Debtor marks obligation paid (`Outstanding -> Pending Confirmation`). | Pass | — |
| **TC-19** | Pending confirmation state tracked with timestamps and audit metadata. | Pass | — |
| **TC-20** | Creditor confirms repayment (`Pending Confirmation -> Confirmed`); net debt becomes 0. | Pass | — |
| **TC-21** | Creditor rejects unreceived repayment; obligation reverts to `Outstanding`. | Pass | — |
| **TC-22** | Unauthorized users cannot confirm/reject settlements (HTTP 403). | Pass | — |
| **TC-23** | Concurrent confirmations settle debt exactly once (idempotent; verified on Memory store; Atlas replica-set fixture blocked by DEF-12). | Pass | DEF-12 |
| **TC-24** | Members with unsettled debts blocked from leaving; settled members can leave. | Pass | DEF-08 |
| **TC-25** | Organizer removes member per unsettled-debt rules. | Pass | — |
| **TC-26** | Former members can rejoin the group using a valid invitation link. | Pass | — |
| **TC-27** | VietQR payload generated for valid bank info; missing info handled without data leak. | Pass | DEF-11 |
| **TC-28** | Chronological expense & settlement history UI verified on deployed app. | Pass | — |
| **TC-29** | Non-creator members blocked from editing/deleting another member's expense (HTTP 403). | Pass | — |
| **TC-30** | Payer-only participant rejected on expense creation and edit (HTTP 400). | Pass | — |
| **TC-31** | `GET /debts` timed out (>15s) with 100 expenses on Render free tier due to N+1 user-lookup queries in `debts.py` (single-expense P95 = 1.78s). | **Fail** | DEF-13 |
| **TC-32** | HTTPS enforced on deployed Vercel frontend (`https://splitnest-frontend-six.vercel.app`) & Render backend (`https://splitnest-1pic.onrender.com/health`, HTTP 200). | Pass | — |
| **TC-33** | Data persistence verified across 20/20 consecutive runs on deployed Render backend + MongoDB Atlas. | Pass | — |
| **TC-34** | Cross-browser smoke test (Chrome, Edge, Firefox, Mobile) passed. | Pass | — |
| **TC-35** | Keyboard navigation and text contrast >= 4.5:1 verified. | Pass | — |
| **TC-36** | End-to-end usability walkthrough completed. | Pass | — |
| **TC-37** | CI runs on PRs to `main`; GitHub branch protection verification pending repo admin confirmation. | Blocked | — |

---

## 3.3 Defect List

| ID | Summary | Severity | Priority | Status | Found by (TC) | Fixed in (Commit / PR) |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **DEF-01** | MongoDB index creation in `store.py` caused startup failures in certain initializations | High | High | Closed | TC-01 | `d8ef5fd` |
| **DEF-02** | Bank details payload mismatch between frontend and backend | Medium | High | Closed | TC-04, TC-27 | `b83b289`, `e64d12c` |
| **DEF-03** | Render deployment startup and `gunicorn` configuration failures | High | High | Closed | TC-32 | `ce12f4d`, `c3395eb` |
| **DEF-04** | `create_app(test_config)` failed to isolate test overrides across CI suites | Medium | Medium | Closed | TC-17..23, CI | `4cbf0bf` |
| **DEF-05** | Minor UI alignment issues on group and debt views | Low | Low | Closed | TC-28 | `b8c1c2f` |
| **DEF-06** | Invite button remains visible to non-organizers; backend blocks via RBAC without clear UI feedback | Medium | Medium | Open | TC-07, Manual | — |
| **DEF-07** | `/groups` list and "People in your groups" member count out of sync with group detail view | Medium | Medium | Open | TC-08, Manual | — |
| **DEF-08** | Solo organizer cannot leave their own empty group (`"Organizer cannot leave their own group"`) | Low | Low | Open | TC-24, Manual | — |
| **DEF-09** | Bank details form accepts implausible formats (e.g., numeric-only bank/holder name) | Low | Low | Open | TC-04, Manual | — |
| **DEF-10** | Registration accepts numeric-only passwords (only 6–128 char length enforced) | Low | Low | Open | TC-02, Manual | — |
| **DEF-11** | Amount range (`1`–`1,000,000,000 VND`) lacks warnings for NAPAS 24/7 cap (`< 500,000,000 VND`) and bank minimums | Low | Low | Open | TC-11, TC-27 | — |
| **DEF-12** | MongoDB Atlas test fixtures (`test_debts_mongo.py`, `test_invitation.py`) use 47-byte DB names exceeding Atlas's 38-byte limit | Medium | Medium | Open | TC-23, MongoDB | — |
| **DEF-13** | `GET /api/groups/<id>/debts` times out (>15s) with 100 expenses on Render free tier due to N+1 `user_store.find_by_id()` queries in `src/backend/debts.py` | Medium | Medium | Open | TC-31 | — |

> **Future Enhancement (Not a Defect):** Field-level edit history for modified expenses (`UC-11`) is not part of the current PA4 scope (`UC-18` covers creation/settlement trail) and is recommended for a future release.

---

## 3.4 Unit Tests and Coverage

- **Backend (`pytest 8.4.2` + `pytest-cov`):** **307 collected** (`299 passed, 8 skipped, 0 failed`; 8 MongoDB Atlas replica-set tests are blocked by `DEF-12` when run against Atlas). Overall coverage: **80%** statement & branch (`1,461` statements, `456` branches; `store.py` at **63%**). Core business logic modules achieved **85%–100%** (`access_control.py`, `errors.py`, `expense_rules.py` at 100%; `auth.py` at 99%; `expenses.py`, `groups.py` at 93%; `debts.py` at 86%).
- **Frontend (`Jest 30.5.2`):** **13 suites, 82 tests passed, 0 failed**. Overall: **70.41% Stmts / 67.14% Branch**. Business logic (`src/frontend/utils/`): **92.18% Stmts / 91.95% Branch** (`split.js`, `inputValidation.js`, `id.js` at 100%; `debtService.js` at 100% Stmts / 92% Branch).
- `[INSERT SCREENSHOT 1: Backend Pytest Coverage]`
- `[INSERT SCREENSHOT 2: Frontend Jest Coverage]`

---

## 3.5 Automated System Tests

Implemented with **Playwright (`@playwright/test`)** against the live local Flask backend (`USER_STORE=memory`) and Vite frontend — covering **3 Use Cases × 2 scenarios (6/6 passed)**:

| Use Case | Scenario | Test Script | Result |
| :--- | :--- | :--- | :---: |
| **UC-01** (Register) | Main flow: Register new user & redirect to `/groups` | [`src/frontend/e2e/system.spec.js`](../../src/frontend/e2e/system.spec.js) | **Pass** |
| **UC-01** (Register) | Exception flow: Reject duplicate email & show alert | [`src/frontend/e2e/system.spec.js`](../../src/frontend/e2e/system.spec.js) | **Pass** |
| **UC-02** (Sign In) | Main flow: Valid login & redirect to `/groups` | [`src/frontend/e2e/system.spec.js`](../../src/frontend/e2e/system.spec.js) | **Pass** |
| **UC-02** (Sign In) | Exception flow: Invalid password rejected on `/login` | [`src/frontend/e2e/system.spec.js`](../../src/frontend/e2e/system.spec.js) | **Pass** |
| **UC-05** (Create Group) | Main flow: Create group & redirect to `/groups/<id>?tab=members` | [`src/frontend/e2e/system.spec.js`](../../src/frontend/e2e/system.spec.js) | **Pass** |
| **UC-05** (Create Group) | Exception flow: Reject empty group name with validation message | [`src/frontend/e2e/system.spec.js`](../../src/frontend/e2e/system.spec.js) | **Pass** |

- `[INSERT SCREENSHOT 3: Playwright E2E Run (6 passed)]`

---

## 3.6 Continuous Integration

- **Workflow:** [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) — triggered on `push` and `pull_request` to `main`.
- **Jobs:**
  1. `backend-tests`: Runs `pytest --cov=src/backend` and uploads `backend-coverage` XML artifact.
  2. `frontend-tests-and-build`: Runs `npm run test:coverage` (Jest), uploads `frontend-coverage`, and runs `npm run build` (Vite).
- `[INSERT SCREENSHOT 4: GitHub Actions Green Checkmarks on PR to main]`
