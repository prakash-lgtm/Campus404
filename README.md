# Campus404 — Gamified Debugging Platform

A containerized full-stack coding campus focused on debugging challenges, built with **React**, **FastAPI**, **SQLAlchemy**, **MySQL / SQLite**, **Nginx**, and **Judge0**.

---

## Architecture Overview

Nginx provides a single-origin gateway across services:

- **Frontend Arena (`/`):** React + Vite interface for browsing labs, fixing broken code snippets, tracking XP, and unlocking hints after repeated attempts.
- **Backend API (`/api/*` -> FastAPI):** Exposes student endpoints (`/labs`, `/labs/{id}/levels`, `/submissions`, `/health`) and server-rendered admin CRUD views (`/admin`).
- **Admin Security:** `/admin` routes are protected via HTTP Basic authentication (`ADMIN_USERNAME` and `ADMIN_PASSWORD`).
- **Execution Engine:** Submits solutions to Judge0 when `JUDGE0_URL` is configured, with a deterministic contract-matching evaluator fallback for local development (see [`docs/judge0/judge0_contract.md`](docs/judge0/judge0_contract.md)).

---

## Folder Structure

```text
.
├── .github/workflows/ci.yml   # Backend unit tests + frontend lint & build CI
├── client/                    # React + Vite debugging arena UI
├── docs/                      # Admin panel specs & Judge0 API contract
├── infra/                     # Nginx single-origin reverse proxy config
├── sandbox/                   # Judge0 sandbox configuration notes
├── server/                    # FastAPI app, SQLAlchemy models, Jinja2 admin panel, tests
├── docker-compose.yml         # Full MySQL, FastAPI, React, Judge0, Nginx stack
└── .env.example               # Environment variable template
```

---

## Getting Started

### Option 1: Docker Compose (Full Stack)

1. Clone the repository:
   ```bash
   git clone https://github.com/prakash-lgtm/Campus404.git
   cd Campus404
   ```

2. Configure environment variables:
   ```bash
   cp .env.example .env
   ```
   Set strong values for `MYSQL_ROOT_PASSWORD`, `MYSQL_PASSWORD`, `ADMIN_PASSWORD`, and `JUDGE0_PG_PASSWORD`.

3. Start the containers:
   ```bash
   docker compose up --build
   ```
   - Student UI: `http://localhost/`
   - Admin Console: `http://localhost/admin` (uses `ADMIN_USERNAME` / `ADMIN_PASSWORD`)

> **Windows Note:** Judge0 container isolation depends on Linux cgroups; on Windows hosts where Judge0 cannot boot, leave `JUDGE0_URL` unset in local backend testing to use the deterministic evaluator fallback.

### Option 2: Local Development (Without Docker)

**Backend (SQLite default when `DATABASE_URL` is unset):**

```bash
cd server
pip install -r requirements.txt
ADMIN_PASSWORD=dev-admin-password uvicorn main:app --reload --port 8000
```

**Frontend:**

```bash
cd client
npm install
npm run dev
```
Open `http://localhost:3000` (Vite proxies `/api/*` to `http://localhost:8000`).

---

## Verification

- **Backend tests:**
  ```bash
  cd server
  python -m unittest discover -s tests -v
  ```
- **Frontend lint & production build:**
  ```bash
  cd client
  npm run lint
  npm run build
  ```

---

## Contributing & License

- Contributions are welcome—see [CONTRIBUTING.md](CONTRIBUTING.md).
- Licensed under the [MIT License](LICENSE).
