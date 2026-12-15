# STETS — Spor Tesisi ve Ekipman Takip Sistemi

**Sports Facility and Equipment Tracking System**

STETS is a web application for managing a single sports complex. It handles fields and facilities, sports equipment, stock and maintenance in one place, so these no longer need to be tracked on paper or in scattered spreadsheets. The user interface is in Turkish.

> **Status:** Shared foundation under construction. The project skeleton runs; features are not implemented yet.

---

## Features

- **Authentication and roles:** e-mail/password login, account lock after repeated failed attempts, role-based access control, user management, password change and reset.
- **Equipment and inventory:** product categories, counted and serial-numbered equipment, stock entries, withdrawals and corrections, full movement history, search and filters.
- **Minimum stock alerts:** automatic "Düşük Stok" (low stock) alerts that resolve themselves when stock is replenished.
- **Assignment and return (Zimmet):** equipment assigned to staff and athletes with a quantity and due date, partial and full returns, condition tracking (Sağlam / Hasarlı / Kayıp), and overdue tracking.
- **Facilities and fields:** facility records, status (open, under maintenance, faulty, closed) with change history, and availability.
- **Turf maintenance:** periodic maintenance plans, automatic next-date calculation, maintenance records, and upcoming/overdue maintenance alerts.
- **Fault and repair tracking:** fault reports for equipment and facilities, a repair workflow, scrapping with administrator approval, and a list of unusable equipment.
- **Dashboard and reports:** summary indicators, stock / movement / maintenance / usage reports, and PDF and Excel export.
- **Audit log:** a record of critical actions.

Out of scope: accounting, payroll and online payments.

## User roles

| Role | Responsibilities |
|---|---|
| **Yönetici** (Administrator) | User management, facility definition, scrap approval, all reports and the dashboard |
| **Depo Sorumlusu** (Warehouse Manager) | Products and stock, stock movements, equipment assignment and returns |
| **Teknik Personel** (Technical Staff) | Maintenance plans and records, facility status, fault inspection and repair |

Staff and athletes who receive equipment are recorded as persons in the system but do not log in.

## Team

| Member | GitHub | Module |
|---|---|---|
| Kusai (repository owner) | [@SoDiablo](https://github.com/SoDiablo) | Core system, authentication, dashboard, reporting and integration |
| Lina | [@Linassar](https://github.com/Linassar) | Equipment and inventory management |
| Hussam | [@HUSSAM-ALSHARIF](https://github.com/HUSSAM-ALSHARIF) | Assignment and return management |
| Hilana | [@hilananassar](https://github.com/hilananassar) | Facilities, maintenance and fault management |

## Technology

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript, Vite, React Router, TanStack Query, React Hook Form + Zod, Recharts |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy 2, Alembic, APScheduler |
| Database | MySQL 8.4 (`utf8mb4`, `utf8mb4_turkish_ci`) |
| Security | JWT session cookie, bcrypt password hashing |
| Reports | ReportLab (PDF), openpyxl (Excel) |
| Tooling | pytest, Vitest + React Testing Library, Ruff, ESLint + Prettier, GitHub Actions |

API documentation (OpenAPI / Swagger UI) is served by the backend at `/api/docs`.

## Getting started

### Prerequisites

| Tool | Version |
|---|---|
| Python | **3.12 or newer** (3.12 is the minimum; CI tests 3.12 and 3.14) |
| Node.js | 24 LTS or newer (npm included) |
| Docker Desktop / Docker Engine | with Docker Compose v2 — runs MySQL 8.4 and Mailpit |
| Git | 2.23 or newer |

Without Docker you may install MySQL 8.4 locally instead; create the `stets` and `stets_test` databases with `utf8mb4_turkish_ci` and a user matching `.env`.

All commands below start in the **repository root** (the `Stets` folder) unless a step says otherwise.

### 0. Get the code

```bash
git clone https://github.com/SoDiablo/Stets.git
cd Stets
```

You are now on `main`. Team members create their own branch from it (see [Contributing](#contributing-team-members)).

> **Online demo:** a temporary public demo can be deployed on Railway with the `Dockerfile` in the
> repository root. The exact dashboard steps are in [docs/DEPLOY.md](docs/DEPLOY.md).

### 1. Configure the environment

```bash
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
```

Edit `.env` and set your own `DB_PASSWORD`, `JWT_SECRET` (a long random text) and `APP_DEMO_PASSWORD` (password of the demo accounts, at least 8 characters). Do this **before** the first `docker compose up`: MySQL stores the password when it creates its data the first time. Never commit `.env`.

### 2. Start MySQL and Mailpit

```bash
docker compose up -d
docker compose ps             # mysql should become "healthy"
```

- MySQL listens on `127.0.0.1:3306` (databases `stets` and `stets_test`).
- Mailpit catches development e-mail: SMTP `127.0.0.1:1025`, web UI http://localhost:8025.

### 3. Backend (first terminal)

```bash
cd backend
python -m venv .venv          # Windows without "python" on PATH: py -3.12 -m venv .venv
# Activate the virtual environment — again in every new terminal before backend commands:
#   Windows PowerShell:  .\.venv\Scripts\Activate.ps1
#   macOS / Linux:       source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head          # create / update the database schema
python -m app.seed            # demo users and categories (safe to run again)
uvicorn app.main:app --reload --port 8000
```

If PowerShell refuses to run `Activate.ps1` ("running scripts is disabled"), allow scripts for your user once and try again: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

The server keeps this terminal busy. Check: http://localhost:8000/api/v1/health returns `{"status":"ok"}`; Swagger UI at http://localhost:8000/api/docs.

Demo accounts (fictional, development only; password = your `APP_DEMO_PASSWORD`):

| Role | E-mail |
|---|---|
| Yönetici | `yonetici@stets.local` |
| Depo Sorumlusu | `depo@stets.local` |
| Teknik Personel | `teknik@stets.local` |

### 4. Frontend (second terminal, from the repository root)

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173 and log in with a demo account. Requests to `/api` are proxied to the backend on port 8000, so the backend from step 3 must be running.

### Troubleshooting

| Problem | Fix |
|---|---|
| `Access denied for user 'stets_app'` after changing `DB_PASSWORD` | MySQL kept the password from its first start. Reset the local database (this deletes its data): `docker compose down -v`, then `docker compose up -d`, `alembic upgrade head`, `python -m app.seed`. |
| `docker compose up` fails: port 3306 (or 1025/8025) already in use | Another MySQL or Mailpit is running. Stop it, or set another `DB_PORT` in `.env` (the backend reads the same value). |
| Backend tests fail to connect | Docker must be running (`docker compose ps` shows mysql "healthy"). |
| `npm run dev` page shows errors for `/api` | Start the backend first (step 3). |

### Running checks

| | Backend (`backend/`, venv active) | Frontend (`frontend/`) |
|---|---|---|
| Lint | `ruff check .` | `npm run lint` |
| Format | `ruff format .` | `npm run format` |
| Type check | — | `npm run typecheck` |
| Tests | `pytest` | `npm test` |
| Build | — | `npm run build` |

Backend tests use a real MySQL test database (`DB_TEST_NAME`, default `stets_test`), so MySQL must be running (`docker compose up -d`). The test run drops and recreates that database; it never touches `DB_NAME`.

CI runs all of these on every Pull Request.

### Writing tests

Backend — every test runs in a transaction that is rolled back afterwards:

```python
from tests.clients import ApiClient
from tests.factories import make_equipment


def test_warehouse_manager_sees_the_product(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, name="Futbol Topu", stock_qty=8)

    response = depo_client.get(f"/api/v1/equipment/{ball.equipment_id}")

    assert response.status_code == 200
```

| Fixture | Gives you |
|---|---|
| `db_session` | Database session on the test database |
| `client` | API client without a session (401 tests) |
| `yonetici_client`, `depo_client`, `teknik_client` | API client logged in as a new user of that role (`.user` is the user) |
| `role_client` | Runs the test once for each role |
| `client_as(role, user=None, **fields)` | Extra logged-in clients in one test |

`tests/factories.py` has one `make_<table>(db_session, **overrides)` function per table. Factories only insert rows; they do not apply business rules (test those through services or the API). Two checks run with every test run: `tests/core/test_import_graph.py` (module boundaries) and `tests/core/test_no_delete.py` (no DELETE routes or delete code).

Frontend building blocks (use these; ask the repository owner before adding variants):

| Need | Use |
|---|---|
| Page layout (breadcrumb, title, action, content) | `<Page>` from `src/shared/ui/Page.tsx` — content is centered, max 1280 px; `<Page wide>` uses the full width |
| Buttons, fields, table, tabs, modal, toast, badges, empty/error/loading states | `src/shared/ui/` — all of them are shown at http://localhost:5173/tasarim (development only) |
| Turkish labels and badge colors for enum codes | `src/shared/labels/tr.ts` |
| API calls | `api.get / post / patch` from `src/shared/api/client.ts` (errors arrive as `ApiError`) |
| Current user and role checks | `useAuth()`, `usePermission()` from `src/shared/hooks/useAuth.ts` |
| Numbers and dates | `formatNumber`, `formatDate`, `formatDateTime` from `src/shared/format.ts` |

List and table pages with many columns (stock, assignments, reports) can use `wide`; all other pages use the default.

Frontend — `mockApi` from `src/test/api-mock.ts` replaces `fetch` for one test:

```ts
mockApi({
  'GET /api/v1/auth/me': { user_id: 1, full_name: 'Ayşe Yılmaz' },
  'POST /api/v1/auth/login': apiError(401, 'INVALID_CREDENTIALS', 'E-posta adresi veya parola hatalı.'),
})
```

## Contributing (team members)

- Each member works only on their own feature branch:

  | Member | Branch |
  |---|---|
  | Kusai | `feature/sodiablo-core` |
  | Lina | `feature/linassar-inventory` |
  | Hussam | `feature/hussam-alsharif-assignments` |
  | Hilana | `feature/hilananassar-facilities` |

  Create it once from the latest `main`: `git switch main`, `git pull`, `git switch -c <your-branch>`, `git push -u origin <your-branch>`. Later, bring in new work from `main` with `git pull --no-rebase origin main`.

- Each module already exists as an empty skeleton that is registered in the app. Work only in your own folders:

  | Member | Backend | Frontend |
  |---|---|---|
  | Lina | `backend/app/modules/inventory/`, `backend/tests/inventory/` | `frontend/src/features/inventory/` |
  | Hussam | `backend/app/modules/assignments/`, `backend/tests/assignments/` | `frontend/src/features/assignments/` |
  | Hilana | `backend/app/modules/facilities/`, `backend/tests/facilities/` | `frontend/src/features/facilities/`, `maintenance/`, `faults/` |

  Endpoints go in your `router.py`, rules in `service.py`, queries in `repository.py`, request/response models in `schemas.py`, scheduled jobs in `jobs.py`. Pages and sub-pages go in your feature folder's `routes.ts`. Shared files (`backend/app/main.py`, `backend/app/core/`, `backend/app/models/`, `backend/migrations/`, `backend/tests/conftest.py`, `frontend/src/app/`, `frontend/src/shared/`, dependency and config files) change only through the repository owner.

- Open a Pull Request to `main`. CI must pass; the repository owner reviews and merges (merge commits, so every member's commits stay attributed).
- No direct pushes to `main` and no force pushes.
- Never commit `.env` files, credentials or local planning folders. `.gitignore` already excludes them.

## License

University course project. All rights reserved by the team members unless stated otherwise.
