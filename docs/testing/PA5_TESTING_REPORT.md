# 3. Testing (PA5 — Ready to Copy into Google Docs / PA5 Report)

> **Note for Tester (Ngô Phúc Khang — AR-109):**
> All content below is written in English and follows the exact 6 subsections of the `Testing` section in `pa/PA5/PA5-Implementation-Testing-Deployment.docx`.
> Items marked `[TO FILL AFTER AR-110]` or `[INSERT SCREENSHOT]` are the only placeholders remaining before final submission.

---

## 3.1 Test Execution Summary

| Level | Planned | Executed | Passed | Failed | Blocked |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Unit** (Backend Pytest + Frontend Jest) | 389 | 381 | 381 | 0 | 8 *(MongoDB-only tests skipped locally; 0 failed)* |
| **Integration** (API & Workflow Suites, PA4 TC-01..TC-30) | 29 | 29 | 29 | 0 | 0 |
| **System** (Playwright E2E + NFR/Infra TC-31..TC-37) | 10 *(6 E2E + 4 NFR/Infra)* | 6 | 6 | 0 | 4 *(TC-31, TC-32, TC-33, TC-37 awaiting AR-110 deployment)* |
| **Acceptance** (Manual UI, Browser, Accessibility, Usability: TC-28, TC-34..TC-36) | 4 | 0 *(pending manual sign-off)* | 0 | 0 | 4 *(to be updated after manual checklist)* |
| **Total (PA4 Test Case Matrix: TC-01..TC-37)** | **37** | **29** | **29** | **0** | **8** *(4 manual + 4 deployment NFR)* |

### Exit Criteria Assessment (from PA4 Test Plan Section 4.2)

1. **100% of test cases covering Must-have features (F01–F04) executed:** **Met for all automated functional cases** (`TC-01`..`TC-23`, `TC-29`, `TC-30` executed and passed via `pytest`, `jest`, and Playwright E2E). Secondary/manual UI cases (`TC-28`, `TC-34`–`TC-36`) are scheduled for final manual sign-off.
2. **All business rules (BR-01 to BR-14) verified successfully:** **Met.** Verified through `src/backend/tests/test_pa4_test_cases.py`, `src/backend/tests/test_use_cases.py`, `src/backend/tests/test_debts.py`, and frontend unit suites (`split.test.js`, `debtService.test.js`, `inputValidation.test.js`).
3. **No Critical or High severity defects remain open regarding core payment workflows or data integrity:** **Met.** All identified defects (see Section 3.3) have been resolved and regression-tested with 0 failing tests.
4. **Persistence test passes across 20 test runs (NFR-07 / TC-33):** **[Pending AR-110 Deployment]** Automated verification script (`scripts/verify_nfr_pa5.py`) is prepared and will be executed against the deployed Render + MongoDB Atlas environment upon completion of AR-110.

---

## 3.2 Test Case Results

| Test Case | Related UC / Req | Actual Result | Status | Defect ID |
| :--- | :--- | :--- | :---: | :---: |
| **TC-01** | UC-01, UC-04 / FR-01, FR-05, NFR-03 | User registered with optional bank details; password stored as bcrypt hash (never plaintext). Verified via `test_pa4_test_cases.py` & Playwright `system.spec.js`. | Pass | — |
| **TC-02** | UC-01 / FR-02 | Duplicate email rejected with HTTP 409; password length boundaries (<6, >128) rejected with HTTP 400. Verified via Pytest & Playwright. | Pass | — |
| **TC-03** | UC-02 / FR-03, FR-04 | Valid credentials issue session token and redirect to `/groups`; invalid password rejected with HTTP 401 and error alert. Verified via Pytest & Playwright. | Pass | — |
| **TC-04** | UC-04 / FR-05, FR-06, NFR-12 | Bank details viewed and updated in profile without external bank verification. | Pass | DEF-02 |
| **TC-05** | UC-03 / FR-07, FR-08, NFR-02 | Sign-out invalidates active session token and blocks subsequent protected API requests with HTTP 401. | Pass | — |
| **TC-06** | UC-05 / FR-09, FR-10 | Group created with creator assigned as organizer; invitation link & token generated. Verified via Pytest & Playwright `system.spec.js`. | Pass | — |
| **TC-07** | UC-06 / FR-11, FR-12, FR-16 | Organizer retrieves invitation link/QR; non-organizers and outsiders denied with HTTP 403. | Pass | — |
| **TC-08** | UC-07 / FR-13, FR-17 | Valid invite token adds member to group; duplicate join attempt rejected gracefully. | Pass | — |
| **TC-09** | UC-07 / FR-14, FR-13 | Expired/invalid invitation tokens and unauthenticated join attempts rejected properly. | Pass | — |
| **TC-10** | UC-08 / FR-15, FR-16, NFR-12 | Members view member list without exposing other members' private bank details; outsiders denied with HTTP 403. | Pass | — |
| **TC-11** | UC-09 / FR-18, FR-21, FR-22, NFR-05 | Equal split BVA (e.g., 100,000 VND / 3 = 33,334 + 33,333 + 33,333 VND) sums exactly to total with whole-VND integers. | Pass | — |
| **TC-12** | UC-09 / FR-23, FR-24, NFR-05 | Expense creation generates exact pairwise debt obligations matching split shares. | Pass | — |
| **TC-13** | UC-09 / FR-18, FR-19, FR-20 | Non-positive, non-integer amounts and non-member participants rejected with HTTP 400. | Pass | — |
| **TC-14** | UC-10 / FR-25 | Group members can view complete expense details and participant breakdown (`test_use_cases.py::test_uc10_view_expense_details`). | Pass | — |
| **TC-15** | UC-11 / FR-26, FR-27, NFR-05 | Creator can edit/delete an unlocked expense; debts recalculate accurately. | Pass | — |
| **TC-16** | UC-11 / FR-28, FR-26 | Expense is locked against edit/delete once any repayment report is submitted. | Pass | — |
| **TC-17** | UC-12 / FR-29, FR-30 | Pairwise net debt summary accurately reflects outstanding balances. | Pass | — |
| **TC-18** | UC-13 / FR-31, FR-32, FR-36 | Debtor marks obligation as paid; status transitions `Outstanding -> Pending Confirmation`. | Pass | — |
| **TC-19** | UC-13, UC-14 / FR-37, FR-38 | Pending confirmation state tracked with timestamps and audit metadata. | Pass | — |
| **TC-20** | UC-14 / FR-33, FR-37, FR-39 | Creditor confirms repayment; status transitions `Pending Confirmation -> Confirmed` and net debt reduces to 0. | Pass | — |
| **TC-21** | UC-14 / FR-28, FR-34, FR-39 | Creditor rejects unreceived repayment; obligation reverts to `Outstanding` and remains unpaid. | Pass | — |
| **TC-22** | UC-14 / FR-35, NFR-02 | Unauthorized users (debtor or third party) cannot confirm/reject creditor settlements (HTTP 403). | Pass | — |
| **TC-23** | UC-14 / FR-37, FR-38, NFR-06 | Concurrent confirmation requests settle the debt exactly once (idempotent / race-safe). | Pass | — |
| **TC-24** | UC-15 / BR-08 | Member with unsettled debts is blocked from leaving the group; settled member can leave cleanly. | Pass | — |
| **TC-25** | UC-16 | Organizer can remove member according to unsettled-debt rules (`test_payment_and_membership_workflows.py`). | Pass | — |
| **TC-26** | UC-07 | Former member can rejoin group with a valid invitation link (`test_use_cases.py`). | Pass | — |
| **TC-27** | UC-17 | VietQR payload generated with valid recipient bank info; rejected cleanly when bank details are missing without leaking data. | Pass | — |
| **TC-28** | UC-18 | *[TO FILL AFTER MANUAL CHECK]* Chronological expense & settlement history UI verified in browser. | Blocked | — |
| **TC-29** | UC-11 / FR-26, NFR-02 | Non-creator group member cannot edit or delete another member's expense (HTTP 403). | Pass | — |
| **TC-30** | UC-09, UC-11 / FR-18, FR-26, BR-05 | Expense where payer is the sole participant is rejected on both creation and edit (HTTP 400). | Pass | — |
| **TC-31** | NFR-01 | *[TO FILL AFTER AR-110]* Run `scripts/verify_nfr_pa5.py` against deployed Render backend (target: P95 ≤ 3s, 10 concurrent users, 100 expenses). | Blocked | — |
| **TC-32** | NFR-04 | *[TO FILL AFTER AR-110]* HTTPS enforcement verified on deployed Vercel frontend and Render backend URLs. | Blocked | — |
| **TC-33** | NFR-07 | *[TO FILL AFTER AR-110]* Data persistence across 20 independent runs verified against MongoDB Atlas. | Blocked | — |
| **TC-34** | NFR-09 | *[TO FILL AFTER MANUAL CHECK]* Smoke test across Chrome, Edge, Firefox, and mobile viewport. | Blocked | — |
| **TC-35** | NFR-10 | *[TO FILL AFTER MANUAL CHECK]* Keyboard navigation (Tab/Enter/Esc) and text contrast ratio ≥ 4.5:1 verified. | Blocked | — |
| **TC-36** | NFR-08 | *[TO FILL AFTER MANUAL CHECK]* Usability walkthrough of core flow (Register -> Create Group -> Add Expense -> Settle). | Blocked | — |
| **TC-37** | NFR-11 | *[TO FILL AFTER AR-110 / GITHUB CHECK]* GitHub Actions CI pipeline (`.github/workflows/ci.yml`) runs on PRs to `main`; branch protection verification pending repo admin confirmation. | Blocked | — |

---

## 3.3 Defect List

| ID | Summary | Severity | Priority | Status | Found by (TC) | Fixed in (Commit / PR) |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **DEF-01** | MongoDB index creation in `store.py` caused startup failures in certain store initializations | High | High | Closed | TC-01, Integration | `d8ef5fd` (`fix: hinder index creation in store.py`) |
| **DEF-02** | Flat bank details payload mismatch caused inconsistent bank-info serialization between frontend and backend | Medium | High | Closed | TC-04, TC-27 | `b83b289`, `e64d12c` (`fix: flat bank details` / reverted & standardized) |
| **DEF-03** | Render deployment startup & configuration issues (`gunicorn`, environment handling) | High | High | Closed | TC-32, Deployment | `ce12f4d`, `c3395eb` (`fix: attempt to patch Render deployment`) |
| **DEF-04** | `create_app(test_config)` in `src/backend/app.py` failed to apply test overrides cleanly across isolated test suites (`test_app.py`, `test_debts.py`) in CI | Medium | Medium | Closed | TC-17..TC-23, CI | `4cbf0bf` (`merge: sync with main and fix test suites for CI (AR-106)`) |
| **DEF-05** | Frontend layout/display alignment issues on group and debt views | Low | Low | Closed | Manual UI / TC-28 | `b8c1c2f` (`fix: adjust frontend display`) |

---

## 3.4 Unit Tests and Coverage

- **Backend Unit & API Test Suite**
  - **Framework:** `pytest 8.4.2` with `pytest-cov 6.3.0` (`--cov=src/backend --cov-branch`)
  - **Test Count:** **307 tests collected** (`299 passed, 8 skipped, 0 failed`; 7 MongoDB-specific tests in `test_debts_mongo.py` and 1 test in `test_invitation.py` are skipped automatically when no live MongoDB URI is configured).
  - **Overall Coverage (`src/backend`):** **80%** combined statement & branch coverage (`1,461 statements, 250 missed; 456 branches, 60 partial`).
  - **Business Logic Layer Coverage:**
    - `access_control.py`: **100%**
    - `errors.py`: **100%**
    - `expense_rules.py`: **100%**
    - `auth.py`: **99%**
    - `expenses.py`: **93%**
    - `groups.py`: **93%**
    - `app.py`, `users.py`, `vietqr.py`: **89%**
    - `debts.py`: **86%**
    - `invitations.py`: **85%**
    - `split_calculator.py`: **75%**
    - *(Note: `store.py` is at **63%** because its MongoDB adapter branches are only executed when connected to a live MongoDB instance.)*

- **Frontend Unit & Component Test Suite**
  - **Framework:** `Jest 30.5.2` (`jest-environment-jsdom`)
  - **Test Count:** **13 test suites, 82 tests passed, 0 failed**.
  - **Overall Coverage:** **70.41% Statements | 67.14% Branches | 60.65% Functions | 69.93% Lines**.
  - **Business Logic / Utilities Layer (`src/frontend/utils/`):** **92.18% Statements | 91.95% Branches | 97.67% Functions | 90.65% Lines** (`split.js`, `inputValidation.js`, and `id.js` achieved **100%** statement & branch coverage; `debtService.js` achieved **100%** statements and **92%** branches).

- **Screenshots:**
  - `[INSERT SCREENSHOT 1: Terminal output of pytest --cov=src/backend --cov-branch --cov-report=term-missing]`
  - `[INSERT SCREENSHOT 2: Terminal output of npm --prefix src/frontend run test:coverage]`

---

## 3.5 Automated System Tests

End-to-end (E2E) browser system tests were implemented using **Playwright (`@playwright/test`)** running against the live local Flask backend (`USER_STORE=memory`) and Vite React frontend (`http://127.0.0.1:5173`). The suite covers **3 core Use Cases × 2 scenarios each (6 automated E2E scenarios)** — exceeding the minimum requirement of 2 use cases × 2 scenarios.

| Use Case | Scenario | Test Script (File / Link) | Result |
| :--- | :--- | :--- | :---: |
| **UC-01** (Account Registration) | Main flow: Register a new account and redirect to `/groups` | [`src/frontend/e2e/system.spec.js`](../../src/frontend/e2e/system.spec.js) (`UC-01 Main Flow`) | **Pass** |
| **UC-01** (Account Registration) | Exception flow: Reject registration with an already-registered email and display alert | [`src/frontend/e2e/system.spec.js`](../../src/frontend/e2e/system.spec.js) (`UC-01 Exception Flow`) | **Pass** |
| **UC-02** (Sign In) | Main flow: Sign in with valid credentials and enter `/groups` | [`src/frontend/e2e/system.spec.js`](../../src/frontend/e2e/system.spec.js) (`UC-02 Main Flow`) | **Pass** |
| **UC-02** (Sign In) | Exception flow: Reject sign-in with an invalid password and stay on `/login` | [`src/frontend/e2e/system.spec.js`](../../src/frontend/e2e/system.spec.js) (`UC-02 Exception Flow`) | **Pass** |
| **UC-05** (Create Group) | Main flow: Create a private group and redirect to `/groups/<id>?tab=members` | [`src/frontend/e2e/system.spec.js`](../../src/frontend/e2e/system.spec.js) (`UC-05 Main Flow`) | **Pass** |
| **UC-05** (Create Group) | Exception flow: Reject empty group name and show `"Give your group a name."` | [`src/frontend/e2e/system.spec.js`](../../src/frontend/e2e/system.spec.js) (`UC-05 Exception Flow`) | **Pass** |

- **How to execute locally:**
  ```powershell
  npm --prefix src/frontend run test:e2e
  ```
- **Screenshot:**
  - `[INSERT SCREENSHOT 3: Terminal output showing 6 passed in Playwright E2E run]`

---

## 3.6 Continuous Integration

- **CI Configuration:** [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)
- **Triggers:** Automatically executed on every `push` to `main`, every `pull_request` targeting `main`, and manually via `workflow_dispatch`.
- **Pipeline Stages (2 parallel jobs on `ubuntu-latest`):**
  1. **`backend-tests` (Backend Tests — Pytest):**
     - Checks out repository and sets up Python 3.12 with `pip` caching.
     - Installs dependencies from `src/backend/requirements-dev.txt`.
     - Executes `pytest --cov=src/backend --cov-report=term-missing --cov-report=xml:coverage-backend.xml`.
     - Uploads `backend-coverage` XML report as a GitHub Actions artifact (14-day retention).
  2. **`frontend-tests-and-build` (Frontend Tests & Build):**
     - Checks out repository and sets up Node.js 22 with `npm` caching (`src/frontend/package-lock.json`).
     - Installs dependencies via `npm ci`.
     - Executes `npm run test:coverage` (Jest unit & coverage suite).
     - Uploads `frontend-coverage` report as a GitHub Actions artifact (14-day retention).
     - Runs `npm run build` (Vite production bundle verification) to catch build/syntax regressions before merge.
- **Screenshot:**
  - `[INSERT SCREENSHOT 4: GitHub Actions green checkmarks for both jobs on a Pull Request to main]`
