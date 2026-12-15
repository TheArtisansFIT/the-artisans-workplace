# MISC 11.1 — Backend Workflow, API Contract Integrity, and PA3 Architecture

Sections 1–3 record the pre-implementation audit. See [Implementation status and follow-ups](#implementation-status-and-follow-ups) for the current state on `misc-11.1`.

## 1. Backend issues

These findings were verified by inspecting the backend source, existing tests, and the PA requirements. The proposed fixes are follow-up work.

### 5.1 Expense allocation uses request order instead of fixed member-ID order

- **Verified:** [`_split_shares()`](../../../src/backend/store.py#L635) deduplicates participants with `list(dict.fromkeys(participant_ids))`, preserving request order. Reordering the same participants can change who receives the extra đồng. The create route and both store update paths use this calculation.
- **Requirement:** [PA2 FR-21](../../../pa/PA2/T01-PA2.pdf) specifies fixed member-ID order for remainder allocation. FR-22 requires the shares to add up to the total exactly.
- **Follow-up:** Allocate over sorted, unique member IDs and align the frontend preview and API reference. The [existing remainder test](../../../src/backend/tests/test_expenses.py#L115) uses `100000` for two participants and has no remainder; add a case with an indivisible amount and reversed request order.

### 5.2 Expense creation and update accept payer-only participant lists (P0)

- **Verified:** [`_validate_expense_input()`](../../../src/backend/expenses.py#L76) checks that participant IDs belong to the group, but does not require an ID other than `paidBy`. POST can therefore accept a payer-only list. PUT accepts partial input, so changing only the payer or only the participants can also produce an invalid expense.
- **Requirement:** [PA3 Section 8, item 4](../../../pa/PA3/T01-PA3.pdf) requires exactly one payer and at least one participant other than the payer (FR-18, UC-09).
- **Follow-up:** Enforce the rule on creation and on the merged expense state inside the update lock or transaction. Use the existing `400 validation_error` shape with `error.fields.participantIds`. Test both one-field edit cases and verify that a rejected edit leaves the expense and obligations intact.

### 5.3 Authorization policy is spread across modules (P1)

- **Verified:** [`auth.py`](../../../src/backend/auth.py#L90) shares session authentication via `login_required()`. Group existence, active membership, and organizer checks live in [`groups.py`](../../../src/backend/groups.py#L51); [`expenses.py`](../../../src/backend/expenses.py#L61) performs its own membership check; and [`store.py`](../../../src/backend/store.py#L604) checks the debtor or creditor role for repayment actions. [`debts.py`](../../../src/backend/debts.py#L8) imports private group guards from another blueprint.
- **PA3 mapping:** [PA3](../../../pa/PA3/T01-PA3.pdf) specifies `AccessControl.requireMember()` and `requireRole()` as shared authorization entry points. The current layout is an architecture deviation; the review did not establish an authorization bypass.
- **Follow-up:** Share the authorization policy across group, expense, and debt operations, preserve existing HTTP responses, and keep repayment actor checks within their existing lock or transaction.

### 5.4 Split calculation is embedded in persistence (P1)

- **Verified:** The pure [`_split_shares()`](../../../src/backend/store.py#L635) function lives in `store.py`. The expense create route imports it from the store, and both the memory and MongoDB update paths call it there.
- **PA3 mapping:** [PA3](../../../pa/PA3/T01-PA3.pdf) describes `SplitCalculator` as a stateless component that can be tested independently of database and session code.
- **Follow-up:** Extract `calculate_shares(amount, participant_ids)` to `src/backend/split_calculator.py` and have create and both update paths use it. Pair this extraction with the allocation fix in 5.1.

### 5.5 Backend import requires MongoDB configuration before store selection (P1)

- **Verified:** [`app.py`](../../../src/backend/app.py#L25) imports `ping_server` at module load. [`database/connection.py`](../../../src/database/connection.py#L10) raises if neither `MONGODB_URI` nor `MONGO_URI` is defined, so `USER_STORE=memory` cannot start without a URI. The [test fixture](../../../src/backend/tests/conftest.py#L10) stubs that import. The ping and expense store also use the environment-backed connection, while the user and group stores use Flask's effective configuration, so overrides can select different database settings.
- **Related evidence:** [MISC 11.2 — Document Local Run Prerequisites](../24127459/MISC_11.2.md).
- **Follow-up:** Select storage before connecting, use one effective MongoDB configuration, and verify memory startup without the stub, MongoDB configuration overrides, and `/health` storage reporting.

## 2. API contract integrity

Verified against Flask routes, store mappings, frontend services, existing tests, and the [API reference](../../../docs/api/API.md). The notes below distinguish current behavior from follow-up work.

### 6.1 Repayment status representation

| Obligation state | PA3 / MongoDB | API | Frontend local state |
| --- | --- | --- | --- |
| Unsettled | `Outstanding` | `unpaid` | `unpaid` |
| Awaiting decision | `Pending Confirmation` | `pending` | `pending` |
| Settled | `Confirmed` | `paid` | `settled` |

The [store](../../../src/backend/store.py#L845) maps the database states to the wire values. The [frontend expense service](../../../src/frontend/services/expenseService.js#L41) passes incoming `paid` through unchanged, while the [balance selectors](../../../src/frontend/utils/selectors.js#L11) recognize `settled` as terminal. Normalize `paid` to `settled` at the frontend API boundary. Report statuses are separate: `pending`, `confirmed`, and `rejected`. Rejecting a report restores the obligation to `unpaid`.

### 6.2 Authoritative debt identifiers and state

[`GET /api/groups/:groupId/debts`](../../../docs/api/API.md#L785) returns authoritative obligation IDs, amounts, states, latest report details, and totals for the signed-in debtor or creditor. The [frontend currently hydrates debts from the expense list](../../../src/frontend/context/DataContext.jsx#L65), which omits obligations. That path generates synthetic `debt_…` IDs and marks the reconstructed debts `unpaid`. Expense create/update responses already preserve server IDs when they include obligations, but repayment actions still modify local state.

For API-backed groups, read the debt endpoint and use server mutation responses. Report creation takes an **obligation ID**; confirm/reject take a **report ID**. Keep the existing server `obg_…` convention and treat IDs as opaque. [Expense edits can replace obligation IDs](../../../src/backend/tests/test_expense_snapshots.py#L7), so refresh debts after edits. Keep synthetic IDs confined to local demo data.

### 6.3 Request and response contracts

| Aspect | Verified contract and exceptions |
| --- | --- |
| Authentication | Protected routes use a bearer token and derive the actor server-side. Login, registration, and health are public. [Auth guards](../../../src/backend/auth.py#L66) |
| Resource identifiers | Application-generated string IDs. The server uses `obg_…` for obligations and `rpt_…` for reports. The [repository convention](../../../AGENTS.md#L135) now matches existing obligation IDs. |
| Currency | Whole-VND integers. Create requires a positive integer; an obligation may be zero. Explicit `amount: null` on PUT can reach `int(None)`, and there is no explicit shared bound for BSON and JavaScript integer ranges. [Validation](../../../src/backend/expenses.py#L90) · [PUT](../../../src/backend/expenses.py#L254) |
| Success responses | Debt GET returns `200 {debts, summary}`; reporting returns `201 {report, debt}`; confirm/reject return `200 {report, debt}`. Other routes have endpoint-specific contracts, e.g. expense DELETE returns `204` with no body. The API reference's blanket no-token statement conflicts with login and registration returning tokens. [Debt responses](../../../src/backend/debts.py#L68) · [API reference](../../../docs/api/API.md#L50) |
| Validation failure | `400 validation_error` for field validation and nonempty report creation bodies. Routes requiring a JSON object can instead return `400 invalid_request`. [Expense JSON parsing](../../../src/backend/expenses.py#L42) · [Report creation](../../../src/backend/debts.py#L86) |
| Authentication failure | `401 unauthorized` for protected-route session failures; wrong login credentials use `401 invalid_credentials`. [Auth handlers](../../../src/backend/auth.py#L90) |
| Authorization failure | `403 forbidden` for insufficient permissions. Debt routes require active membership; only the debtor may report and only the creditor may decide. [Membership](../../../src/backend/debts.py#L25) · [Repayment actor](../../../src/backend/store.py#L604) |
| Missing or cross-group resource | `404 not_found` after earlier guards pass. A nonmember of an existing path group gets `403` before nested resource lookup, and a nonempty report body is rejected before obligation lookup. [Debt guards and handlers](../../../src/backend/debts.py#L25) |
| Invalid state transition | `409 conflict` for invalid repayment transitions and editing/deleting locked expenses. A rejected report stays decided; the debtor can submit a new report for the reopened obligation. [Lifecycle tests](../../../src/backend/tests/test_debts.py#L63) |
| Database failure | `503 database_unavailable` for request-time `PyMongoError`. Startup errors are outside this handler, and `/health` does not ping on every request. [App handlers](../../../src/backend/app.py#L94) |
| Bank-detail privacy | Reviewed group, expense, and debt responses omit bank details. Login also returns the owner's bank details via the shared user serializer, which is broader than the [profile-only owner rule](../../../AGENTS.md#privacy-and-security). The authorized debtor payment-info endpoint is missing; the frontend creditor lookup still uses seed data. [User projection](../../../src/backend/auth.py#L31) · [Known gaps](../../../docs/api/API.md#L855) |

### 6.4 Repayment request body

`POST /api/groups/:groupId/debts/:obligationId/repayment-reports` requires a bearer token and **zero body bytes**. Even `{}` is rejected with `400 validation_error` (`error.fields.body`), as are whitespace and caller-supplied amounts. The server uses the stored obligation amount. Retain this [documented behavior](../../../docs/api/API.md#L811): [tests](../../../src/backend/tests/test_debts.py#L52) verify invalid bodies leave the obligation unpaid, with no report and no expense lock. Confirm/reject do not enforce the same body rule.

## 3. Mapping to PA3 architecture

| PA3 expectation | Verified implementation and treatment |
| --- | --- |
| **Explicit UML service classes** (§4.2–4.3) | [Group/invitation](../../../src/backend/groups.py#L115), [expense](../../../src/backend/expenses.py#L175), and [debt](../../../src/backend/debts.py#L68) workflows are implemented as blueprint functions and store methods. Document the responsibility mapping. `GroupService` coverage is partial: leave/remove remain planned. |
| **Domain entity objects** (§4.2–4.3) | Application records are dictionaries; [store mappers](../../../src/backend/store.py#L882) translate them to/from MongoDB documents. Document the representation. |
| **Expense and debt service responsibilities** (§4.3.7–4.3.8) | [`ExpenseStore`](../../../src/backend/store.py#L568) handles persistence for both. Retain and document the transaction boundary: edits replace obligations, and report creation updates the report, obligation, and expense lock together. |
| **Centralized `AccessControl`** (§4.2, design principles) | Guards are distributed across modules. Refine as described in **5.3**, preserving HTTP errors and keeping repayment actor checks inside the lock or transaction. |
| **Stateless `SplitCalculator`** (§4.2, design principles) | The calculator is pure but lives in the store. Extract it per **5.4** and fix remainder order per **5.1**. |
| **Edit/delete eligibility derived from repayment history** (§4.3.4, FR-28; PA2 BR-08) | [Stores](../../../src/backend/store.py#L1033) check both an explicit `locked` field and report existence. Report creation sets the lock in the same transaction; rejection does not clear it. Retain it as a concurrency safeguard. |
| **Domain obligation status names** (§4.3.5, §5.2) | MongoDB retains the PA3 labels; the API translates them. Retain the wire values and document the mapping in **6.1**. |
| **Logical UUID identifiers** (§5.2) | Storage and API use application strings, including existing `obg_…` obligation IDs, while a [unique index](../../../src/backend/store.py#L874) preserves the logical `(expense_id, debtor_id)` key. Document this mapping; no ID migration is needed. |
| **`ExpenseShare` for every participant** (§5.2, FR-22–24) | [Mongo stores](../../../src/backend/store.py#L916) persist `participant_ids` on expenses and `share_amount` on non-payer obligations. The payer's share is not separately persisted. Record this as a logical data-model deviation; decide whether to persist every share or revise PA3 to describe the denormalized design. |
| **Group description** (§4.2, §5.2, SCR-04) | The UML group and data table omit `description`, while SCR-04 asks for it and the [store persists it](../../../src/backend/store.py#L462). Document the field in the model. |
| **Group capacity** (§8 item 3, FR-09/FR-13, UC-05/UC-07) | `maxMember` is [stored on creation](../../../src/backend/groups.py#L140), but the [join handler](../../../src/backend/invitations.py#L81) does not enforce it. Treat §8 item 3 as the intended requirement despite its omission from §5.2. Enforce capacity for new active memberships without changing the existing-member response; test concurrent joins for the last slot and reconcile the PA3 text. |
| **Input lengths** (§4.3 and §5.2) | Expense descriptions are capped at 120 in the API/MongoDB versus 255 in PA3; registration display names at 80 versus PA3's 100; and the group form caps names at 80 while the API accepts up to 100 and PA3 specifies `VARCHAR(100)`. Reconcile frontend validation, API rules, and storage limits field by field. [Expense validator](../../../src/backend/expenses.py#L81) · [Registration](../../../src/backend/auth.py#L107) · [Group form](../../../src/frontend/components/modals/CreateGroupModal.jsx#L97) |

### Implementation status and follow-ups

- **1–2 Expense rules:** POST rejects payer-only expenses; PUT rejects invalid merged states inside the memory lock or MongoDB transaction and rejects explicit `amount: null`. The standalone split calculator and frontend use fixed member-ID order. Existing stored obligations are not recalculated retroactively.
- **3 Capacity:** Invitation joins enforce `maxMember` for new active memberships and retain `200` for existing active members. Memory serializes admissions with a lock; MongoDB serializes them through a shared group-document write in the membership transaction. The last-slot regression is covered by memory and opt-in replica-set tests.
- **4 Debt integration:** API-backed groups hydrate from server debt and member endpoints, refresh after expense writes, and use authoritative obligation/report IDs. The frontend maps `paid` to `settled`, sends zero bytes for report creation, and keeps demo settlement local.

| Follow-up | Status | Implementation or next step |
| --- | --- | --- |
| **5: Startup/configuration** | **Implemented** | The [app factory](../../../src/backend/app.py) selects memory or MongoDB first. Mongo mode pings once and injects one database into all stores. `/health` reports the active mode. Tests cover URI-free startup, explicit memory precedence, effective settings, connection failure, and cleanup on failed initialization. |
| **5: Authorization consolidation** | **Implemented** | [`access_control.py`](../../../src/backend/access_control.py) shares group, membership, role, expense ownership, and repayment checks. Authentication stays in `auth.py`; repayment checks still run inside store locks or transactions. Tests cover inactive membership in addition to existing authentication, role, and cross-group cases. |
| **6: Privacy and token contract** | **Implemented** | Register and login still return tokens. Those routes and `/api/auth/me` return identity without bank details. The caller's own profile and bank-detail mutation responses retain the bank fields. The frontend fetches them on the profile screen and removes legacy bank fields from its persisted session snapshot. The [API reference](../../../docs/api/API.md) documents the distinction. |
| **6: Field lengths and integer bounds** | **Implemented** | Aligned expense, group, registration and bank-detail forms with the API and applicable MongoDB field rules. Expenses accept 1–255 trimmed description characters and 1–1,000,000,000 whole VND. Boundary tests cover rejected writes, Unicode, JavaScript conversion, and BSON types. |
| **6: `ExpenseShare`** | **Implemented — replica-set verification pending** | Stores persist one allocation per participant, including zero and the payer if selected. Expense reads return stored allocations; create, edit and delete update them atomically with obligations. The [legacy backfill](../../../src/backend/README.md#backfill-expense-shares-on-existing-databases) preserves historical allocations, repayment reports and locks. |
