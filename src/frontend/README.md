# SplitNest frontend

SplitNest is a shared-expense manager for small groups. The React application
uses the Flask REST API for account registration, sign-in, sign-out, and bank
details; MongoDB provides persistent account storage.

## Stack

- React 19 + Vite
- JavaScript / JSX
- React Router DOM
- Plain CSS (tokens, reusable components, screen styles)
- Lucide React icons

## Run locally

```bash
cd frontend
npm install
npm run dev
```

Vite serves the app on <http://localhost:5173>. To check the production bundle:

```bash
npm run build
npm run preview
```

## Demo account

The Flask API seeds a sample account: `minh.le@example.com` / `password123`.
Configure MongoDB as described in `src/backend/README.md`, then start the
backend and frontend:

```bash
# terminal 1, from src
python -m flask --env-file ../.env --app backend.app:create_app run

# terminal 2, from the repository root
cd src/frontend
npm run dev
```

Register creates a MongoDB-backed account, duplicate emails are rejected, and
sign-out invalidates the server session. Sessions are stored in
`localStorage` under `splitnest.token` (or `sessionStorage` when “Remember me”
is unchecked), and the user snapshot is stored under `splitnest.session`.

## Screens and routes

| Screen | Route |
| --- | --- |
| Login | `/login` |
| Register | `/register` |
| Group list / dashboard | `/groups` |
| Create group (modal) | `/groups/new` |
| Group workspace: expenses | `/groups/:groupId?tab=expenses` |
| Group workspace: debts & settlements | `/groups/:groupId?tab=debts` |
| Group workspace: members & invite | `/groups/:groupId?tab=members` |
| Expense detail (modal) | `/groups/:groupId/expenses/:expenseId` |
| Add / edit expense (modal) | `/groups/:groupId/expenses/new`, `/groups/:groupId/expenses/:expenseId/edit` |
| Debt detail and repayment (modal) | `/groups/:groupId/debts/:debtId` |
| Join group by invite | `/join/:inviteToken` |
| Profile & bank details | `/profile` |

Invite links are generated per group from the backend (`GET /api/groups/:groupId/invitation`) and have the form `/join/:joinCode`. The demo seed invite links no longer drive the join flow.

## Project structure

```
components/
  groups/     Expense, debt, and member tab content
  layout/     App shell, auth layout, protected routes, brand
  modals/     Route-backed create/edit/detail dialogs
  ui/         Buttons, fields, modals, notices, avatars, QR placeholder
context/      Auth and in-memory data providers
data/         Seed groups, members, expenses, debts, and bank details
pages/        Route-level screens
services/     HTTP, auth, group, expense, debt, member, profile, and storage logic
styles/       Design tokens plus base, layout, component, and screen CSS
utils/        Formatting, selectors, equal splitting, QR placeholder
App.jsx       Route table
main.jsx      App entry point and provider setup
```

## Data and API integration

Authentication, sessions and bank details use the Flask API through
`services/httpClient.js` and `services/authService.js`. Group, expense, debt,
member and profile behavior is isolated in their respective services.
API-backed groups use invitation preview/join, active members, expenses, debts,
and repayment endpoints. Demo groups continue to use `data/seedData.js`.
Session restoration uses `/api/auth/me` for identity only. The profile screen
loads saved bank details through `/api/users/me` and keeps them in screen state,
outside the browser session snapshot.
`context/DataContext.jsx` coordinates UI state and delegates domain operations
to those services. The working copy is persisted in `localStorage` as one record
per group, expense and debt under the `splitnest.data.v2.*` keys, so a refresh
does not discard a demo session and adding one record does not rewrite the
whole data model. API-backed group references are retained across reloads,
while their expenses and debts are fetched for the signed-in account rather than
restored from demo storage. Data saved by older builds under `splitnest.data.v1` is
migrated automatically. To reset the demo, clear site data for
`localhost:5173`.

The Vite dev server proxies `/api` to `http://127.0.0.1:5000`. Set
`VITE_API_BASE_URL` to point at a different API origin for production (see
`src/frontend/.env.example`). VietQR rendering is an illustrative local
placeholder and is not a functional payment code.

## Deployment

- Build with `npm run build`. The app is a SPA using `BrowserRouter`; serve
  `index.html` for every frontend route (SPA fallback) so deep links and page
  refreshes work, e.g. `/groups/:groupId/expenses/new`.
- Assets are root-relative (`/assets/...`). Deploy at the root path, or set
  the Vite `base` option in `vite.config.js` for subpath hosting.
- The frontend and backend must share an origin, or set `VITE_API_BASE_URL`
  and add the frontend origin to the backend `CORS_ORIGINS`.
- Serve over HTTPS in production; session tokens persist in browser storage.
- Required backend production settings: `SECRET_KEY`, `SEED_DEMO_USER=false`,
  `MONGODB_URI`, `CORS_ORIGINS`, `PUBLIC_APP_URL` (see `.env.example`).
- Provision MongoDB indexes once: `python src/database/initialize.py`.

## Notes

- The layout is desktop-first with tablet and mobile breakpoints. Wide tables
  scroll inside their own container on small screens.
- Modals are route-backed, so browser back/forward and deep links work.
- Expense editing locks once a repayment request exists, matching the intended
  settlement rules.
- The expense form accepts 1–255 trimmed description characters and whole
  amounts from 1 to 1,000,000,000 VND. API-backed expense details and personal
  share totals use the stored allocations; local demo expenses are calculated
  from seed or local data.
