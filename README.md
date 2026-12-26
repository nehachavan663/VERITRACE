# VERITRACE

**Evidence, verified.** VERITRACE is an AI-powered research and citation verification
workspace. It will take an AI-generated answer, isolate each factual claim, and check that
claim against the actual text of its cited sources — returning supported, contradicted,
unsupported, or insufficient-evidence verdicts with clickable evidence.

> **Current status: Phase 1 — Database and authentication.** VERITRACE has a PostgreSQL
> schema for registered accounts, guest identities, and revocable server-side sessions;
> Argon2id password hashing; JWT-backed auth endpoints; and a premium, account-aware
> interface with sign-in, registration, guest access, protected workspace routes, and
> sign-out. Claims, source ingestion, web search, and citation verification are deliberately
> **not** implemented yet. See [Roadmap](#roadmap).

---

## What works in Phase 1

- **Database foundation:** Alembic revision `0002_auth` creates `users` and `user_sessions`
  with UUID keys, unique lowercase emails, account-type check constraints, foreign keys,
  and indexes. Guest identities use `is_guest=true` with no email or password.
- **Account authentication:** `POST /api/v1/auth/register`, `/login`, `/guest`, `/me`, and
  `/logout`. Passwords are hashed with Argon2id via `pwdlib`; login runs a dummy hash check
  for unknown emails to reduce account-enumeration timing signals.
- **Revocable JWT sessions:** access tokens carry `sub`, `sid`, `type`, `iss`, `aud`, `iat`,
  and `exp`. Every protected request validates the token **and** checks the live
  `user_sessions` row, so logout immediately invalidates the token server-side.
- **Premium auth UI:** editorial login and registration screens with inline validation,
  password visibility toggle, loading/error/success states, guest access, and responsive,
  reduced-motion-safe layouts.
- **Account-aware app:** landing-page calls to action adapt to the session; `/login` and
  `/register` are public-only; `/workspace` is protected; the header, sidebar, and mobile
  navigation show the active account, guest state, and sign-out control.
- **Foundation retained:** live API/PostgreSQL health indicator, structured JSON errors,
  restricted CORS, OpenAPI docs, Alembic drift checks, and Docker/Render/Vercel/CI configs.

**Not in Phase 1:** claim extraction, source fetching, web search (Tavily), LLM calls
(Gemini), evidence retrieval, contradiction detection, citation verification, research
mode, and verification history.

---

## Architecture at a glance

```
Browser (React SPA)
   │  HTTP /api/v1  (Axios + TanStack Query)
   ▼
FastAPI API ──► Run orchestrator (later phases; background stages in-process)
   │
   ├──► Research pipeline (Mode 2): search → fetch → extract → cited draft
   │
   └──► Verification engine (shared by Mode 1 and Mode 2)
           sources → chunks → claims → evidence → verdicts → report
   │
   ├──► Provider adapters (Gemini Flash, Tavily; swappable via environment)
   └──► PostgreSQL
```

Both product modes will reuse one verification engine. Approved decisions: **Gemini Flash**
(LLM), **Tavily** (search), **guest mode + email/password** (auth), **PostgreSQL full-text
search first** (optional embeddings later), and **Vercel + Render + Neon** deployment.
Product rules, verdict definitions, safety guardrails, and in-process job limitations are
documented in [`docs/architecture.md`](docs/architecture.md).

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript 7, Vite 8, Tailwind CSS v4, React Router 7, TanStack Query 5, Axios, lucide-react |
| Backend | Python 3.12+ (tested on 3.13), FastAPI, Pydantic v2, pydantic-settings, Uvicorn |
| Data | PostgreSQL 16, SQLAlchemy 2.1 (async), asyncpg, Alembic |
| Quality | pytest, pytest-asyncio, Ruff, mypy, Vitest, Testing Library, oxlint |
| Ops | Docker, Docker Compose, GitHub Actions, Render, Vercel, Neon |
| Later phases | Gemini Flash, Tavily, trafilatura/BeautifulSoup, pgvector only if needed |

---

## Project structure

```text
veritrace/
├── .github/workflows/ci.yml      # lint, type check, tests, build
├── .editorconfig, .gitattributes, .gitignore
├── .env.example                  # Docker Compose variables (.env is ignored)
├── docker-compose.yml            # postgres + backend + frontend
├── render.yaml                   # Render Blueprint for the API
├── AGENTS.md                     # working rules for coding agents
├── README.md
├── docs/
│   └── architecture.md           # approved decisions, guardrails, job limitations
├── backend/
│   ├── app/
│   │   ├── main.py               # FastAPI app factory, CORS, lifespan
│   │   ├── api/
│   │   │   ├── dependencies.py   # DB, settings, current user/session dependencies
│   │   │   └── v1/
│   │   │       ├── router.py
│   │   │       └── endpoints/    # health.py, auth.py
│   │   ├── core/                 # config.py, logging.py, errors.py, security.py
│   │   ├── db/                   # base.py (naming conventions), session.py
│   │   ├── models/               # User, UserSession ORM models
│   │   ├── schemas/              # health.py, auth.py
│   │   ├── providers/            # swappable LLM/search adapters (later)
│   │   ├── services/             # auth.py; verification/research (later)
│   │   └── workers/              # background execution (later)
│   ├── alembic/
│   │   ├── env.py                # async migrations using DATABASE_URL
│   │   ├── script.py.mako
│   │   └── versions/             # 0001_baseline, 0002_auth
│   ├── tests/
│   │   ├── unit/                 # config, security, migrations, health, errors, CORS
│   │   └── integration/          # PostgreSQL readiness, schema, auth flows
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── pyproject.toml            # dependencies + pytest/ruff/mypy config
│   ├── .env.example
│   └── .dockerignore
└── frontend/
    ├── src/
    │   ├── App.tsx, main.tsx, index.css
    │   ├── auth/                 # AuthProvider, auth context, redirect helper, flow tests
    │   ├── components/
    │   │   ├── auth/             # RouteGuards, AuthShell, AuthField, PasswordField
    │   │   ├── layout/           # AppShell, Sidebar, TopBar, AuthControls, Brand, StatusPill
    │   │   └── health/           # SystemStatusPanel
    │   ├── hooks/useSystemHealth.ts
    │   ├── lib/                  # api.ts, authStorage.ts, authMessages.ts
    │   ├── pages/                # LandingPage, LoginPage, RegisterPage, WorkspacePage, NotFound
    │   ├── test/setup.ts
    │   ├── types/                # health.ts, auth.ts
    │   └── App.test.tsx
    ├── public/favicon.svg
    ├── Dockerfile                # build with Node, serve with Nginx
    ├── nginx.conf
    ├── vercel.json               # SPA rewrites for Vercel
    ├── package.json, package-lock.json
    ├── tsconfig*.json, vite.config.ts, .oxlintrc.json
    └── .env.example
```

Files named `.env` are local only and are never committed.

---

## Quick start with Docker Compose

**Prerequisites:** Docker Engine/Desktop with Docker Compose v2.

```bash
cd veritrace
cp .env.example .env        # then set JWT_SECRET_KEY (min 32 chars)
# Generate a local secret with: openssl rand -hex 32
docker compose up --build
```

| Service | URL |
|---|---|
| Frontend | http://localhost:5173 |
| API | http://localhost:8000 |
| Swagger UI | http://localhost:8000/docs |
| Readiness check | http://localhost:8000/api/v1/health/ready |

The backend container waits for PostgreSQL, applies Alembic migrations on start, then
serves the API. Useful commands:

```bash
docker compose logs -f backend
docker compose down          # stop containers, keep data
docker compose down -v       # stop containers and delete the local database volume
docker compose up --build -d # rebuild after dependency changes
```

> If host port `5432` is already used by a local PostgreSQL, set `POSTGRES_PORT=5433` in the
> root `.env`. Only the host mapping changes; containers still talk to `db:5432`.

---

## Local development without Docker

**Prerequisites**

- Python **3.12 or newer** (tested on 3.13.2)
- Node.js **22.12 or newer** and npm (tested on Node 22.23.4)
- PostgreSQL **16** running locally (tested on 16.15)

### 1. Create the local database

```bash
psql -d postgres -c "CREATE ROLE veritrace LOGIN PASSWORD 'veritrace';"
createdb -O veritrace veritrace
```

Skip a statement if the role or database already exists. These credentials are for local
development only. On macOS with Homebrew PostgreSQL 16, `psql`/`createdb` live in
`/opt/homebrew/bin` (add it to `PATH` if needed) and the service can be started with
`brew services start postgresql@16`.

### 2. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env                 # set JWT_SECRET_KEY to a 32+ character secret
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Generate a local `JWT_SECRET_KEY` with `openssl rand -hex 32` and paste it into
`backend/.env`. The API refuses to start if the key is missing or shorter than 32
characters. Authentication-required endpoints expect `Authorization: Bearer <token>`.

- API: http://localhost:8000
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

### 3. Frontend (new terminal)

```bash
cd frontend
npm ci
cp .env.example .env
npm run dev
```

Open http://localhost:5173. The overview page should show **“All systems operational”**
when both the API and PostgreSQL are reachable.

### 4. Confirm connectivity

```bash
curl http://localhost:8000/api/v1/health
# {"status":"ok","service":"VERITRACE API","version":"0.1.0","environment":"development"}

curl http://localhost:8000/api/v1/health/ready
# {"status":"ready","service":"VERITRACE API","checks":{"database":"ok"}}
```

The frontend reads `VITE_API_BASE_URL` and calls those endpoints through an Axios client.
If the API cannot be reached, the page shows an offline state with a **Retry connection**
button; if the API is up but PostgreSQL is not, it reports the degraded state separately.

---

## Environment variables

### Backend — `backend/.env`

| Variable | Default | Purpose |
|---|---|---|
| `APP_NAME` | `VERITRACE API` | Service name in responses and logs |
| `APP_VERSION` | `0.1.0` | Reported API version |
| `ENVIRONMENT` | `development` | `development`, `test`, or `production` (JSON logs in production) |
| `DEBUG` | `false` | FastAPI debug mode; keep `false` in production |
| `API_V1_PREFIX` | `/api/v1` | Mount path for versioned routes |
| `LOG_LEVEL` | `INFO` | Backend log threshold |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:4173` | Comma-separated browser origins allowed to call the API (dev + preview) |
| `DATABASE_URL` | `postgresql+asyncpg://veritrace:veritrace@localhost:5432/veritrace` | PostgreSQL URL |
| `DB_POOL_SIZE` | `5` | SQLAlchemy connection pool size |
| `DB_MAX_OVERFLOW` | `10` | Extra pooled connections allowed under load |
| `DB_POOL_TIMEOUT` | `10` | Seconds to wait for a pooled connection |
| `DB_CONNECT_TIMEOUT` | `5` | Seconds allowed for a new database connection |
| `JWT_SECRET_KEY` | **required** | HMAC signing secret, minimum 32 characters; generate locally, never commit |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm (`HS256`, `HS384`, or `HS512`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `720` | Lifetime of a registered account session (12 hours) |
| `GUEST_SESSION_EXPIRE_MINUTES` | `10080` | Lifetime of a guest session (7 days) |

`DATABASE_URL` accepts `postgresql+asyncpg://`, `postgresql://`, or `postgres://`. For
managed providers, `sslmode` is translated to asyncpg's `ssl` parameter and
`channel_binding` is dropped (asyncpg does not implement it; TLS is still enforced for
`sslmode=require`).

### Frontend — `frontend/.env`

| Variable | Default | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` | `http://localhost:8000/api/v1` | API base URL embedded at build time |
| `VITE_API_DOCS_URL` | `<API origin>/docs` | Target of the “API docs” links |

Vite inlines `VITE_*` values at **build** time. Rebuild after changing them. Never put
secrets in `VITE_*` variables — they are visible to every browser.

### Docker Compose — root `.env` (see `.env.example`)

`POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT`, `BACKEND_PORT`,
`FRONTEND_PORT`, `ENVIRONMENT`, `LOG_LEVEL`, `DEBUG`, `CORS_ORIGINS`,
`JWT_SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`,
`GUEST_SESSION_EXPIRE_MINUTES`, `VITE_API_BASE_URL`, `VITE_API_DOCS_URL`.

### Reserved for later phases

No AI or search keys are needed in Phase 0. The backend `.env.example` reserves
`LLM_PROVIDER=gemini`, `GEMINI_API_KEY`, `SEARCH_PROVIDER=tavily`, `TAVILY_API_KEY`, and
`EMBEDDINGS_PROVIDER=none`. They are not read by the Phase 0 application. Gemini Flash and
Tavily have free tiers; check their current quotas before the hackathon demo.

---

## API — Phase 1

Base path: `/api/v1`

| Method | Path | Purpose | Success |
|---|---|---|---|
| `GET` | `/health` | Liveness; does not touch the database | `200` |
| `GET` | `/health/ready` | Readiness; runs `SELECT 1` on PostgreSQL | `200` ready / `503` not ready |
| `POST` | `/auth/register` | Create an email/password account and issue a session | `201` |
| `POST` | `/auth/login` | Authenticate an account and issue a session | `200` |
| `POST` | `/auth/guest` | Create an anonymous guest identity and session | `201` |
| `GET` | `/auth/me` | Return the authenticated account (`Bearer` token required) | `200` |
| `POST` | `/auth/logout` | Revoke the current session (`Bearer` token required) | `204` |
| `GET` | `/openapi.json`, `/docs`, `/redoc` | OpenAPI schema and interactive docs | `200` |

### Auth request/response shapes

```jsonc
// POST /api/v1/auth/register  (201) — same shape for /login and /guest
// Request: { "email": "you@example.com", "password": "at-least-8-chars" }
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "expires_in": 43200,
  "user": {"id": "<uuid>", "email": "you@example.com", "is_guest": false, "...": "..."}
}
```

- Registrations normalize emails to lowercase. Duplicate emails return `409` with the
  standard error envelope.
- Invalid credentials return `401` with a generic `Invalid email or password.` message.
- `GET /auth/me` returns the user object; missing, expired, invalid, or revoked tokens return
  `401`.
- `POST /auth/logout` sets `revoked_at` on the current session row. Subsequent use of the
  same token fails with `401`.
- Guest users return `is_guest: true` with `email: null`; their tokens expire after 7 days.

`GET /health/ready` when PostgreSQL is unavailable:

```json
{
  "status": "not_ready",
  "service": "VERITRACE API",
  "checks": { "database": "unavailable" }
}
```

Errors use one envelope across HTTP, validation, and unexpected failures:

```json
{
  "error": {
    "code": "not_found",
    "message": "Not Found",
    "details": null
  }
}
```

Liveness is intentionally database-independent so Render can distinguish a starting or
crashed process from a database problem. The Render health check uses readiness because
the API is not useful without its database.

---

## Database and migrations

Alembic uses the async engine and reads `DATABASE_URL` through `app.core.config`, so there
is no duplicate database URL in `alembic.ini`. Revisions:

| Revision | Description |
|---|---|
| `0001_baseline` | Empty baseline that establishes the migration chain |
| `0002_auth` | Creates `users` and `user_sessions` with constraints, FKs, and indexes |

### Phase 1 schema

- **`users`**: `id` (UUID PK), nullable `email` (unique, stored lowercase), nullable
  `password_hash` (Argon2id), `is_guest` (default `false`), `created_at`, `updated_at`.
  A check constraint enforces that guests have neither email nor password hash, while
  registered users have both; another keeps emails lowercase.
- **`user_sessions`**: `id` (UUID PK), `user_id` (FK → `users.id`, `ON DELETE CASCADE`,
  indexed), `expires_at` (indexed), nullable `revoked_at`, `created_at`, `updated_at`.
  Check constraints require `expires_at > created_at` and
  `revoked_at IS NULL OR revoked_at >= created_at`.
- **Relationship:** one `User` has many `UserSession` rows; each session belongs to exactly
  one user. Registered accounts get 12-hour sessions; guests get 7-day sessions.

Tokens are never stored in the database — only the session record and its revocation state.
The signed JWT carries the session id, and the backend requires both a valid signature and
a live, unrevoked, unexpired session row on every protected request.

```bash
cd backend
source .venv/bin/activate
alembic upgrade head        # apply migrations
alembic current             # show current revision
alembic history             # list revisions
alembic check               # fail if models and migrations differ
alembic downgrade -1        # revert one revision
alembic upgrade head --sql  # print SQL without connecting
```

Review every autogenerated migration before committing it.

---

## Tests, linting, and builds

### Backend

```bash
cd backend
source .venv/bin/activate

ruff check .
ruff format --check .
mypy app tests
pytest -q                          # unit tests; DB integration is skipped
RUN_DB_TESTS=1 pytest -q           # includes live PostgreSQL readiness test
RUN_DB_TESTS=1 alembic check
```

- Unit tests cover configuration/JWT validation, Argon2 hashing and JWT claims, migration
  chain/drift, liveness, readiness dependency overrides, error envelopes, OpenAPI
  availability, and CORS allow/reject behavior.
- Integration tests (in `tests/integration/`, requiring `DATABASE_URL` and
  `RUN_DB_TESTS=1`) cover live PostgreSQL readiness, schema constraints/relationships, and
  the full auth lifecycle: register, duplicate emails, login success/failure, guest access,
  validation, `/me`, and logout/token invalidation.
- CI installs dependencies, runs lint/format/type checks, applies migrations, checks
  migration drift, and runs the full test suite against a PostgreSQL service container.

### Frontend

```bash
cd frontend
npm run typecheck
npm run lint
npm test
npm run build
npm run preview        # serves dist/ at http://localhost:4173 (origin allowed in dev CORS default)
```

Frontend tests mock the API client and verify the health/offline/degraded/retry states,
the not-found route, protected-route redirects, sign-in success/failure, registration,
duplicate-email errors, field validation, password visibility toggle, guest access,
session restore, invalid-token cleanup, sign-out revocation, and account-aware landing
actions. The production build is written to `frontend/dist/`.

---

## Deployment — Vercel + Render + Neon

### 1. Neon (PostgreSQL)

1. Create a Neon project and database.
2. Copy the connection string, for example:
   `postgresql://user:password@ep-xxxx.region.aws.neon.tech/neondb?sslmode=require&channel_binding=require`
3. Paste it as `DATABASE_URL` on Render. No manual editing is required: the app switches to
   `postgresql+asyncpg://`, maps `sslmode` to `ssl`, and drops `channel_binding`.

### 2. Render (API)

Either apply the included [`render.yaml`](render.yaml) Blueprint or create a Web Service
manually:

- Runtime: Docker
- Dockerfile path: `backend/Dockerfile`
- Docker context: `backend`
- Health check path: `/api/v1/health/ready`
- Environment variables:

| Key | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `LOG_LEVEL` | `INFO` |
| `DEBUG` | `false` |
| `DATABASE_URL` | Neon connection string (secret) |
| `JWT_SECRET_KEY` | 32+ character secret (generate with `openssl rand -hex 32`) |
| `CORS_ORIGINS` | `https://your-frontend.vercel.app` (no trailing slash) |

The container runs `alembic upgrade head` before starting Uvicorn on Render's `$PORT`.
Render injects `PORT` automatically; do not hardcode it.

> **Render free tier:** services spin down after inactivity, so the first request can take
> tens of seconds. Combined with in-process background jobs, this means long jobs can be
> interrupted by a deploy or spin-down. Read the documented limitations and upgrade path in
> [`docs/architecture.md`](docs/architecture.md#in-process-background-jobs--limitations).

### 3. Vercel (frontend)

1. Import the repository into Vercel and set **Root Directory** to `frontend`.
2. Framework preset: Vite. `frontend/vercel.json` supplies the build command, output
   directory, and SPA rewrite.
3. Add environment variables for Production (and Preview if desired):

| Key | Value |
|---|---|
| `VITE_API_BASE_URL` | `https://<your-render-service>.onrender.com/api/v1` |
| `VITE_API_DOCS_URL` | `https://<your-render-service>.onrender.com/docs` |

4. Deploy, then set `CORS_ORIGINS` on Render to the exact Vercel production origin
   (comma-separate additional origins such as a custom domain).
5. Redeploy the frontend whenever `VITE_*` values change.

---

## Background jobs — Phase 0 limitations

Phase 0 runs no background jobs. When the run pipeline is added, it will start with
in-process asyncio tasks in the API process. That choice keeps the hackathon build simple,
but it is **not durable**: tasks live in process memory, disappear on restart/deploy/Render
spin-down, are not coordinated across multiple instances, and rely on per-process
concurrency limits. Mitigations (single API instance, persisted stage state, startup
recovery, retry action) and the upgrade path (ARQ/Redis worker) are documented in
[`docs/architecture.md`](docs/architecture.md#in-process-background-jobs--limitations).

---

## Security notes for this phase

- Secrets and real credentials are never committed; `.env` files are git-ignored and only
  `.env.example` templates are tracked. `JWT_SECRET_KEY` is required and validated at
  startup (minimum 32 characters).
- Passwords are hashed with Argon2id (`pwdlib`), never stored or logged in plaintext.
  Unknown-email logins still run a dummy Argon2 verification to reduce enumeration timing
  differences, and failed logins return one generic message.
- Access tokens are held in browser `sessionStorage` (cleared when the tab closes) and sent
  as `Authorization: Bearer`. Logout revokes the server-side session row before clearing
  the client token; server-side checks make the revoked token unusable immediately.
- JWT validation enforces signature, issuer, audience, token type, subject, session id, and
  expiry before the session row is checked.
- CORS allows only origins listed in `CORS_ORIGINS`.
- Unexpected exceptions return a generic `internal_error` envelope; auth logs include user
  and session IDs only, never tokens, passwords, or hashes.
- No user-supplied URLs are fetched yet. When Phase 2 adds fetching, SSRF protections
  (scheme allow-list, DNS resolution and private/link-local/metadata IP blocking, redirect
  re-validation, timeouts, size limits) are mandatory. Prompt-injection defenses for
  retrieved content are mandatory in the AI phases.

---

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| 0 | Foundation: workspace, API, DB connection, migrations, tests, CI, deployment config | Complete |
| 1 | Database models + migrations, users, guest mode, email/password auth, account-aware UI | **Complete** |
| 2 | Source ingestion: SSRF-safe fetch, extraction, chunking, dedup, credibility/freshness | Next |
| 3 | Provider abstraction + Gemini adapter, claim extraction with citation mapping | Planned |
| 4 | Verification engine: retrieval, evidence judge, quote grounding, verdicts, report scoring | Planned |
| 5 | Mode 1 workspace: submit answer + URLs, progress, evidence-rich report UI | Planned |
| 6 | Mode 2 research: Tavily search, cited draft, separate verifier pass, report UI | Planned |
| 7 | History, conflict UX, inaccessible-source handling, edge-case polish, responsive QA | Planned |
| 8 | Rate limiting, full test coverage, deployment, monitoring, documentation | Planned |

Each phase is verified before the next begins.

---

## Troubleshooting

| Symptom | Check |
|---|---|
| UI says **API unreachable** | Is Uvicorn running on port 8000? Does `VITE_API_BASE_URL` match the API? Was the frontend restarted after changing `.env`? |
| API online, **database unavailable** | Is PostgreSQL running? Does `backend/.env` `DATABASE_URL` match your role, password, port, and database? Try `curl http://localhost:8000/api/v1/health/ready`. |
| CORS error in browser console | Add the exact frontend origin (scheme + host + port, no trailing slash) to `CORS_ORIGINS` and restart the API. |
| `psql: command not found` | Add PostgreSQL's `bin` directory to `PATH` (Homebrew on Apple Silicon: `/opt/homebrew/bin`). |
| `RUN_DB_TESTS=1 pytest` fails to connect | Start PostgreSQL, verify role/database creation, and confirm `DATABASE_URL`. |
| Docker Compose port already allocated | Change `POSTGRES_PORT` / `BACKEND_PORT` / `FRONTEND_PORT` in root `.env`; update `VITE_API_BASE_URL` if the backend port changes. |
| API exits with a `JWT_SECRET_KEY` validation error | Set a 32+ character `JWT_SECRET_KEY` in `backend/.env` (or root `.env` for Compose). Generate one with `openssl rand -hex 32`. |
| Auth calls return `401` after signing in | The token may be expired or the session revoked; sign in again. Check that the frontend and API use the same API base URL. |
