# PA4 Automated Test Traceability (Sections 4.1 & 4.2)

This document maps all 37 test cases from **T01-PA4 Sections 4.1 & 4.2** to the automated test suites in this repository (`pytest` for backend, `jest` for frontend) and GitHub Actions CI.

## 1. Functional Automated Test Cases (`Automated? = Yes` in PA4 Section 4.1)

All 24 functional test cases marked `Automated? = Yes` are explicitly implemented and verified in [`src/backend/tests/test_pa4_test_cases.py`](../../src/backend/tests/test_pa4_test_cases.py), complemented by unit/integration tests across `src/backend/tests/` and `src/frontend/tests/`.

| PA4 ID | Related UC / Req | Primary Automated Test (`test_pa4_test_cases.py`) | Supporting Suites | Status |
| :--- | :--- | :--- | :--- | :--- |
| **TC-01** | UC-01, UC-04 / FR-01, FR-05, NFR-03 | `test_tc01_register_with_optional_bank_details_and_hashed_password` | `test_auth.py`, `test_use_cases.py` | Pass |
| **TC-02** | UC-01 / FR-02 | `test_tc02_register_rejects_duplicate_email_and_password_boundaries` | `test_auth.py`, `inputValidation.test.js` | Pass |
| **TC-03** | UC-02 / FR-03, FR-04 | `test_tc03_signin_valid_and_invalid_credentials` | `test_auth.py`, `test_use_cases.py` | Pass |
| **TC-04** | UC-04 / FR-05, FR-06, NFR-12 | `test_tc04_view_and_update_bank_details_without_external_verification` | `test_bank_details.py` | Pass |
| **TC-05** | UC-03 / FR-07, FR-08, NFR-02 | `test_tc05_signout_invalidates_session_and_blocks_protected_routes` | `test_auth.py`, `httpClient.test.js` | Pass |
| **TC-06** | UC-05 / FR-09, FR-10 | `test_tc06_create_group_assigns_organizer_and_generates_invitation` | `test_groups.py`, `groupService.test.js` | Pass |
| **TC-07** | UC-06 / FR-11, FR-12, FR-16 | `test_tc07_organizer_retrieves_invitation_non_organizers_denied` | `test_invitation.py`, `qr.test.js` | Pass |
| **TC-08** | UC-07 / FR-13, FR-17 | `test_tc08_join_group_and_prevent_duplicate_membership` | `test_invitation.py`, `joinGroupPage.test.js` | Pass |
| **TC-09** | UC-07 / FR-14, FR-13 | `test_tc09_invitation_expiry_and_auth_boundaries` | `test_invitation.py`, `test_use_cases.py` | Pass |
| **TC-10** | UC-08 / FR-15, FR-16, NFR-12 | `test_tc10_members_view_list_without_bank_details_outsider_denied` | `test_group_members.py`, `test_access_control.py` | Pass |
| **TC-11** | UC-09 / FR-18, FR-21, FR-22, NFR-05 | `test_tc11_and_tc12_equal_split_bva_and_obligation_creation` | `test_split_calculator.py`, `split.test.js` | Pass |
| **TC-12** | UC-09 / FR-23, FR-24, NFR-05 | `test_tc11_and_tc12_equal_split_bva_and_obligation_creation` | `test_expenses.py`, `selectors.test.js` | Pass |
| **TC-13** | UC-09 / FR-18, FR-19, FR-20 | `test_tc13_expense_creation_rejects_invalid_amounts_and_non_members` | `test_expenses.py`, `inputValidation.test.js` | Pass |
| **TC-15** | UC-11 / FR-26, FR-27, NFR-05 | `test_tc15_and_tc16_unlocked_edit_delete_and_lock_after_repayment_report` | `test_expenses.py`, `test_use_cases.py` | Pass |
| **TC-16** | UC-11 / FR-28, FR-26 | `test_tc15_and_tc16_unlocked_edit_delete_and_lock_after_repayment_report` | `test_debts.py`, `test_e2e_workflows.py` | Pass |
| **TC-17** | UC-12 / FR-29, FR-30 | `test_tc17_to_tc22_debt_summary_repayment_lifecycle_and_authorization` | `test_debts.py`, `debtsTab.test.js`, `selectors.test.js` | Pass |
| **TC-18** | UC-13 / FR-31, FR-32, FR-36 | `test_tc17_to_tc22_debt_summary_repayment_lifecycle_and_authorization` | `test_debts.py`, `debtService.test.js` | Pass |
| **TC-19** | UC-13, UC-14 / FR-37, FR-38 | `test_tc17_to_tc22_debt_summary_repayment_lifecycle_and_authorization` | `test_debts.py`, `test_use_cases.py` | Pass |
| **TC-20** | UC-14 / FR-33, FR-37, FR-39 | `test_tc17_to_tc22_debt_summary_repayment_lifecycle_and_authorization` | `test_e2e_workflows.py`, `debtService.test.js` | Pass |
| **TC-21** | UC-14 / FR-28, FR-34, FR-39 | `test_tc17_to_tc22_debt_summary_repayment_lifecycle_and_authorization` | `test_e2e_workflows.py`, `debtService.test.js` | Pass |
| **TC-22** | UC-14 / FR-35, NFR-02 | `test_tc17_to_tc22_debt_summary_repayment_lifecycle_and_authorization` | `test_debts.py`, `test_use_cases.py` | Pass |
| **TC-23** | UC-14 / FR-37, FR-38, NFR-06 | `test_tc23_concurrent_confirmations_settle_once` | `test_debts.py`, `test_debts_mongo.py` | Pass |
| **TC-29** | UC-11 / FR-26, NFR-02 | `test_tc29_non_creator_cannot_edit_or_delete_expense` | `test_expenses.py`, `test_use_cases.py` | Pass |
| **TC-30** | UC-09, UC-11 / FR-18, FR-26, BR-05 | `test_tc30_payer_only_participant_rejected_on_create_and_edit` | `test_use_cases.py` | Pass |

## 2. NFR & Infrastructure Automated Checks (`Automated? = Yes`)

| PA4 ID | Requirement | Verification Method |
| :--- | :--- | :--- |
| **TC-31** | NFR-01 (P95 latency ≤ 3s, 10 concurrent users, 100 expenses) | Benchmark script against warm deployed Render backend |
| **TC-32** | NFR-04 (HTTPS on all deployed pages and APIs) | HTTPS inspection on Vercel frontend & Render API URLs |
| **TC-33** | NFR-07 (Data persistence across 20 runs) | Live deployment persistence check against MongoDB Atlas |
| **TC-37** | NFR-11 (PR blocked when CI job fails) | GitHub Actions (`.github/workflows/ci.yml`) + Branch Protection on `main` |

## 3. Additional Secondary Cases Already Automated (`Automated? = No` in PA4, bonus coverage)

- **TC-14 (UC-10 Expense details):** `test_use_cases.py::test_uc10_view_expense_details`
- **TC-24, TC-25, TC-26 (UC-15/16/07 Leave, Remove, Rejoin):** `test_payment_and_membership_workflows.py`, `test_use_cases.py`, `paymentAndLeaveWorkflows.test.js`
- **TC-27 (UC-17 VietQR privacy & payload):** `test_payment_and_membership_workflows.py::test_vietqr_generation_privacy_validation_and_payload`, `debtService.test.js`, `qr.test.js`
- **TC-28, TC-34, TC-35, TC-36:** Manual UI / browser compatibility / accessibility / usability verification (recorded in PA5).

## 4. How to Run

```powershell
# Run PA4 TC-01..TC-30 traceability suite
.\src\backend\venv\Scripts\python.exe -m pytest src/backend/tests/test_pa4_test_cases.py -v

# Run full Backend Pytest suite with coverage
.\src\backend\venv\Scripts\python.exe -m pytest --cov=src/backend --cov-report=term-missing

# Run full Frontend Jest suite with coverage
npm --prefix src/frontend run test:coverage
```
