# Deployment Environment

SplitNest is a shared expense tracker for groups. It consists of a React 19 + Vite frontend, a Flask (Python) backend REST API, and a MongoDB database. The frontend is hosted on Vercel, the backend on Render, and MongoDB Atlas is used as the production database. No Docker, container, or reverse-proxy configuration is tracked in the repository.

| Component | Hosting | URL | Status |
|-----------|---------|-----|--------|
| Frontend | Vercel | https://splitnest-frontend-six.vercel.app/ | Verified accessible |
| Backend API | Render | https://splitnest-1pic.onrender.com | Verified accessible |
| Health Check | Render | https://splitnest-1pic.onrender.com/health | Returns `{"status":"ok","storage":"mongodb"}` |
| Database | MongoDB Atlas | `MONGODB_URI` (configured) | Not publicly accessible |

**Test accounts.** A seeded development/demo account plus reusable test fixtures are available:

| Role | Email | Password | Notes |
|------|-------|----------|-------|
| Demo user (group owner) | minh.le@example.com | password123 | Seeded by the backend when `SEED_DEMO_USER=true`; development/demo only. |
| Alice (Organizer) | alice.nguyen@example.com | SecurePass123 | Test fixture; bank details configured. |
| Bob (Member) | bob@example.com | — | Test fixture; bank details configured. |
| Charlie (Member) | charlie@example.com | — | Test fixture; no bank details. |
| David (nonmember) | david@example.com | — | Test fixture; not a member of any group. |
| existing@example.com | — | — | Duplicate-registration fixture. |

**Passwords:** Alice's fixture password is `SecurePass123`. Bob, Charlie, and David have no password listed in the fixtures; set one when creating their accounts. `existing@example.com` is used only to verify duplicate registration rejection.

All accounts above are **test/demo fixtures only — not real user credentials**. TC-01 uses separate unregistered emails.

Additional accounts may still be needed:

`[MANUAL INPUT REQUIRED: Register or seed any further test accounts teaching staff need, and record their credentials here. Do not use real user credentials.]`

---

# Release and User Guide

## 2.1 Release Information

No formal release exists for this submission.

| Item | Value |
|------|-------|
| Release version | None assigned |
| Release tag | None exists (`git tag` returns no tags) |
| Release date | Not set |
| Git commit / branch | Working branch `fix/pre-deployment-remediation`, latest commit `3f5a515` (2026-12-15); not merged to `main` |
| GitHub releases | None published |

**Release notes (summary).** The submission includes account management, bank details, group creation and invitations, equal-split expense recording and editing, debts and settlements, repayment reporting and creditor confirm/reject, group membership management (leave/remove), and VietQR payment codes for API-backed groups (local/demo groups use an illustrative placeholder). No version, tag, or release date has been assigned.

`[MANUAL INPUT REQUIRED: Assign a release version and tag (for example `v1.0.0`), record the release date, and confirm the intended submission commit/branch.]`

## 2.2 Installation Guide

Refer to `README.md` and `src/backend/README.md` for the full local setup. Essential steps:

1. Clone the repository and install backend dependencies (`pip install -r src/backend/requirements.txt`) and frontend dependencies (`cd src/frontend && npm install`).
2. Create a `.env` at the repository root with `MONGODB_URI`, `SECRET_KEY`, `CORS_ORIGINS`, and `PUBLIC_APP_URL` (see `.env.example`).
3. Initialize the database once: `python src/database/initialize.py`.
4. Start the backend from `src`: `python -m flask --env-file ../.env --app backend.app:create_app run`.
5. Start the frontend: `cd src/frontend && npm run dev`, then open `http://localhost:5173`.

## 2.3 User Guide

Main user workflows:

- **Authentication:** register, sign in, sign out.
- **Bank details:** add or update bank account information on the profile page; used to identify the repayment receiver and generate VietQR codes.
- **Group management:** create a group, invite/join members, view members, leave a group (organizer can remove members).
- **Expense management:** create a shared expense (equal split), select participants, view expense details, edit or delete an expense (creator only, before any repayment report).
- **Debts and repayments:** view amounts owed/receivable, submit a repayment report as debtor, and confirm or reject a report as creditor.

VietQR payment codes are generated for API-backed groups; local/demo groups show an illustrative placeholder only.

## 2.4 README / Wiki References

- `README.md` — project overview, live-demo URLs, architecture, prerequisites, installation, and run commands.
- `src/backend/README.md` — backend setup, local run commands, health check, and API reference.
- `src/frontend/README.md` — frontend setup, screens and routes, demo account, and deployment notes.

No separate wiki is tracked in the repository.

---

# Working Software Video

No demonstration video has been recorded or uploaded for this submission.

| Item | Information |
|------|-------------|
| Video title | `[MANUAL INPUT REQUIRED: Provide the video title once recorded.]` |
| Hosting platform | `[MANUAL INPUT REQUIRED: Provide the accessible hosting platform (for example YouTube or Vimeo).]` |
| Duration | `[MANUAL INPUT REQUIRED: Provide the duration (maximum 10 minutes).]` |
| Video URL | `[MANUAL INPUT REQUIRED: Record the video and provide its accessible URL.]` |

**Compact demonstration checklist (Must-have features):**

- Register and sign in; add bank details
- Create a group and invite/join members
- Record an equal-split expense and view its details
- View debts and amounts owed/receivable
- Submit a repayment report (debtor) and confirm/reject it (creditor)
- Leave/remove a group member

`[MANUAL INPUT REQUIRED: Record a video of at most 10 minutes demonstrating all Must-have features above, upload it to an accessible platform, and complete the table with its title, platform, duration, and URL.]`
