# VERITRACE

**VERITRACE (AI-powered Research and Citation Verification Engine)** is a hackathon project for **Hack the Flame 2.0, Track 1 – TryProduck, Problem Statement 2**.

> Problem statement: **"The link doesn't back the claim."**

VERITRACE checks AI-generated answers at the **claim** level. Instead of giving a single "looks fine" score, it extracts atomic factual claims, maps them to cited sources, retrieves evidence from ingested source content, validates quoted evidence against extracted source text, and returns a per-claim verdict.

## Problem

AI answers often include citations that are missing, irrelevant, or do not actually support the statement they are attached to. A link being present is not the same as evidence. VERITRACE makes that gap visible by showing which claim was checked, which source was used, what evidence was found, and why a claim is supported, contradicted, unsupported, or lacking enough readable evidence.

## Main features

### Implemented

- **Verify an existing answer** — submit AI-generated text, extract atomic claims, map citation markers to source URLs, ingest cited sources, and verify each claim.
- **Research a new question** — search the web (Tavily), ingest relevant readable sources, generate a cited draft with Gemini, then run the same claim-verification pipeline.
- **Source ingestion** — SSRF-safe URL validation/fetching, HTML/PDF/text extraction, normalization, and chunk storage.
- **Atomic claim extraction** — LLM-based claim extraction with deterministic validation and citation mapping.
- **Citation mapping** — preserves original citation markers/URLs and maps evidence to the cited source.
- **Evidence matching & verdicts** — per-claim verdicts: `SUPPORTED`, `CONTRADICTED`, `UNSUPPORTED`, `INSUFFICIENT_EVIDENCE`.
- **Quote validation** — evidence quotes are checked against extracted source text before being treated as valid evidence.
- **Research/history workspaces** — authenticated users can view and delete owned verification/research sessions; guest mode is supported for temporary access.
- **Authentication** — register/login, guest access, bearer-token auth, current-user endpoint, logout.
- **Provider abstraction** — Gemini (LLM) and Tavily (search) are behind provider interfaces/factories; keys are backend-only.
- **Benchmark-compatible retrieval endpoints** — `/agent-search/find`, `/agent-search/inspect`, `/agent-search/open` for the benchmark contract.

### Planned / not implemented

- Browser extension workflow (not in this repository).
- Embeddings/vector retrieval (reserved config only; not used).
- Public deployment claim/benchmarks beyond what is verified locally.
- Domain authority scoring as proof of correctness (intentionally not implemented).

## Architecture

### Stack

| Layer | Technology | Actual responsibility |
|---|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4 | Landing page, auth screens, workspace UI (Verify, Research, History) |
| API | FastAPI, Pydantic | REST API, request validation, auth dependencies, error handling |
| Data | PostgreSQL, SQLAlchemy (async), Alembic | Users/sessions, sources/chunks, answers/claims, verification/research sessions |
| LLM | Gemini provider abstraction (`google-genai` REST adapter) | Structured claim extraction, draft generation, claim verification |
| Search | Tavily provider abstraction | Web search for research and benchmark `find` |
| Tests/quality | pytest, Ruff, mypy, Vitest, oxlint, TypeScript | Automated checks |

### System diagram

```mermaid
flowchart LR
  U[User Browser] --> FE[React/Vite Frontend]
  FE -->|Bearer token + JSON| API[FastAPI /api/v1]
  FE -->|Benchmark calls| B[FastAPI /agent-search]

  API --> AUTH[Auth & ownership]
  API --> RES[Research engine]
  API --> VER[Verification engine]
  API --> SRC[Source ingestion]
  B --> BR[Benchmark retrieval]

  RES --> TAV[Tavily search provider]
  BR --> TAV
  RES --> SRC
  VER --> SRC
  SRC --> WEB[External web sources]
  WEB --> GUARD[URL validation + SSRF guard + fetch limits]
  GUARD --> EXTRACT[HTML/PDF/text extraction + chunking]

  RES --> GEM[Gemini provider]
  VER --> GEM
  GEM --> VER

  AUTH --> DB[(PostgreSQL)]
  SRC --> DB
  VER --> DB
  RES --> DB
  BR --> DB
```

## Workflows

### A. Verify an existing answer

```mermaid
flowchart TD
  A[User submits answer + optional citation URLs] --> B[Claim extraction]
  B --> C[Atomic claims + deterministic citation mapping]
  C --> D[Source ingestion/reuse for cited URLs]
  D --> E[Evidence matching per claim]
  E --> F[Quote validation against extracted source text]
  F --> G[Per-claim verdict + explanation]
  G --> H[Verification report stored and returned]
```

### B. Research a new question

```mermaid
flowchart TD
  Q[User question] --> S[Tavily web search]
  S --> F1[Normalize/dedupe + filter obvious fixture/irrelevant URLs]
  F1 --> I[SSRF-safe source ingestion]
  I --> F2[Conservative relevance filter using title/snippet/extracted text]
  F2 --> D[Gemini drafts cited answer from ingested excerpts]
  D --> C[Atomic claim extraction]
  C --> V[Existing verification pipeline]
  V --> R[Research session + verification report/history]
```

**Notes:** Relevance filtering is conservative and does not treat domain reputation as proof. If no usable/relevant sources remain, the research session fails with an honest error.

## Project structure

```text
veritrace/
├── README.md
├── AGENTS.md
├── docker-compose.yml
├── render.yaml
├── docs/
│   └── architecture.md
├── backend/
│   ├── .env.example
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── alembic/                  # DB migrations
│   ├── app/
│   │   ├── main.py               # FastAPI app entrypoint
│   │   ├── api/
│   │   │   ├── v1/               # /api/v1 routers/endpoints
│   │   │   └── benchmark/        # /agent-search endpoints
│   │   ├── core/                 # config, auth, errors, logging
│   │   ├── db/                   # SQLAlchemy base/session
│   │   ├── models/               # ORM models
│   │   ├── providers/            # Gemini/Tavily abstractions
│   │   ├── schemas/              # Pydantic request/response schemas
│   │   └── services/             # ingestion, extraction, verification, research
│   └── tests/
│       ├── unit/
│       └── integration/
└── frontend/
    ├── .env.example
    ├── Dockerfile
    ├── vercel.json
    └── src/
        ├── App.tsx               # routes
        ├── auth/                 # auth context
        ├── components/           # UI/workspaces
        ├── lib/                  # API client/utilities
        ├── pages/                # landing/login/register/workspace
        └── types/                # TS types
```

## Setup

### Prerequisites

- Python 3.13+
- Node.js 22.12+ (see `frontend/package.json` engines)
- PostgreSQL (local install or Docker)

### 1. Clone and configure

```bash
git clone <your-repo-url>
cd veritrace
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

Set `JWT_SECRET_KEY` in `backend/.env` (generate with `openssl rand -hex 32`). Keep real keys in `.env` only.

### 2. Start PostgreSQL (optional Docker)

```bash
docker compose up -d db
```

Default local DB settings match `backend/.env.example` (`veritrace` / `veritrace` / `localhost:5432`).

### 3. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

Backend URLs:
- API root: `http://localhost:8000/`
- Docs: `http://localhost:8000/docs`
- Health: `http://localhost:8000/api/v1/health`

### 4. Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend URL: `http://localhost:5173`

## Environment variables

Source of truth: [`backend/.env.example`](backend/.env.example) and [`frontend/.env.example`](frontend/.env.example). Do not commit real credentials.

### Backend (`backend/.env`)

| Variable | Required | Description |
|---|---|---|
| `APP_NAME`, `APP_VERSION`, `ENVIRONMENT`, `DEBUG` | No | App metadata/runtime mode |
| `API_V1_PREFIX` | No | API prefix (default `/api/v1`) |
| `LOG_LEVEL` | No | Logging level |
| `CORS_ORIGINS` | No | Comma-separated allowed browser origins |
| `DATABASE_URL` | Yes | PostgreSQL URL (asyncpg normalized by app) |
| `DB_*` | No | Pool/connect tuning |
| `JWT_SECRET_KEY` | Yes for real auth use | JWT signing secret (min 32 chars) |
| `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `GUEST_SESSION_EXPIRE_MINUTES` | No | Token settings |
| `SOURCE_*` | No | Fetch/extraction/chunking limits |
| `LLM_PROVIDER`, `GEMINI_API_KEY`, `LLM_MODEL`, `LLM_TIMEOUT_SECONDS` | Key required for live LLM | Gemini config (backend-only key) |
| `CLAIM_MAX_ANSWER_CHARS`, `CLAIM_MAX_CLAIMS` | No | Claim extraction limits |
| `SEARCH_PROVIDER`, `TAVILY_API_KEY`, `TAVILY_*` | Key required for live search | Tavily config (backend-only key) |
| `BENCHMARK_*` | No | Benchmark retrieval defaults/timeouts |

If `GEMINI_API_KEY` is missing, answer extraction/verdict generation that needs LLM fails safely with `provider_not_configured` (no fake claims/verdicts). If `TAVILY_API_KEY` is missing, research search cannot run.

## API overview

Base URL: `http://localhost:8000`

### Auth (`/api/v1/auth`)

| Method | Path | Purpose | Auth |
|---|---|---|---|
| POST | `/api/v1/auth/register` | Register and return bearer token | No |
| POST | `/api/v1/auth/login` | Login and return bearer token | No |
| POST | `/api/v1/auth/guest` | Create guest session token | No |
| GET | `/api/v1/auth/me` | Current user | Yes |
| POST | `/api/v1/auth/logout` | Revoke current token | Yes |

### Sources (`/api/v1/sources`)

| Method | Path | Purpose | Auth |
|---|---|---|---|
| POST | `/api/v1/sources` | Submit URL for ingestion/extraction | Yes |
| GET | `/api/v1/sources` | List owned sources | Yes |
| GET | `/api/v1/sources/{source_id}` | Source details/chunks | Yes |

### Claims / Answers (`/api/v1/answers`)

| Method | Path | Purpose | Auth |
|---|---|---|---|
| POST | `/api/v1/answers` | Submit answer for claim extraction | Yes |
| GET | `/api/v1/answers` | List owned answers | Yes |
| GET | `/api/v1/answers/{answer_id}` | Answer + claims | Yes |
| GET | `/api/v1/answers/{answer_id}/claims/{claim_id}` | Claim detail | Yes |

### Verifications (`/api/v1/verifications`)

| Method | Path | Purpose | Auth |
|---|---|---|---|
| POST | `/api/v1/verifications` | Verify answer claims against citation URLs | Yes |
| GET | `/api/v1/verifications` | List verification history | Yes |
| GET | `/api/v1/verifications/by-answer/{answer_id}` | Latest verification for an answer | Yes |
| GET | `/api/v1/verifications/{session_id}` | Verification report detail | Yes |
| DELETE | `/api/v1/verifications/{session_id}` | Delete owned verification session | Yes |

### Research (`/api/v1/research`)

| Method | Path | Purpose | Auth |
|---|---|---|---|
| POST | `/api/v1/research` | Run research (search → draft → verify) | Yes |
| GET | `/api/v1/research` | List research sessions | Yes |
| GET | `/api/v1/research/{session_id}` | Research detail/report | Yes |
| DELETE | `/api/v1/research/{session_id}` | Delete owned research session | Yes |

### Health

| Method | Path | Purpose | Auth |
|---|---|---|---|
| GET | `/api/v1/health` | Liveness | No |
| GET | `/api/v1/health/ready` | Readiness (DB check) | No |

### Benchmark retrieval (`/agent-search`)

| Method | Path | Purpose | Auth |
|---|---|---|---|
| POST | `/agent-search/find` | Search ranked candidates (benchmark contract) | No |
| POST | `/agent-search/inspect` | Inspect ranked excerpts for a URL | No |
| POST | `/agent-search/open` | Fetch/open bounded page content | No |

See [`docs/architecture.md`](docs/architecture.md) for implementation details and limitations.

## Database

Main models (SQLAlchemy): users, auth sessions, sources, source chunks, answers, claims, verification sessions, claim verifications, evidence passages, research sessions. Alembic migrations live in `backend/alembic/versions`.

The database stores extracted source content, claims, verdicts, evidence passages, and research sessions. It does **not** store raw provider API keys.

## Security

- **SSRF protection**: URL validation and fetch guards block unsafe targets (private/local/reserved ranges; redirect checks; DNS resolution checks in fetch path).
- **Prompt injection handling**: user answers/questions/source content are treated as untrusted data in prompts; structured outputs are validated.
- **Auth & ownership**: bearer tokens, hashed passwords, hashed session tokens, ownership checks on stored resources.
- **Secrets**: keys loaded from environment; never exposed to frontend.
- **Evidence validation**: quotes must validate against extracted source text; grounding checks reject ungrounded claims.
- **Provider failures**: safe error codes/messages; no fake fallback verdicts.

## Testing

### Backend

```bash
cd backend
source .venv/bin/activate
ruff check app tests
ruff format --check app tests
mypy app
pytest -q
```

DB integration tests are opt-in and require an isolated test DB:

```bash
RUN_DB_TESTS=1 TEST_DATABASE_URL=postgresql+asyncpg://<user>:<pass>@localhost:5432/<test_db> pytest -q tests/integration
```

Safety note: do not point tests/migrations at a dev/prod DB. The integration test harness refuses unsafe DB names.

### Frontend

```bash
cd frontend
npm run test
npm run typecheck
npm run lint
npm run build
```

## Implementation status

| Phase | Status | Notes |
|---|---|---|
| Phase 0 — Foundation | Complete | FastAPI skeleton, config, DB session, health, logging, CORS |
| Phase 0.1 — UI foundation | Complete | React/Vite/Tailwind workspace shell and routing |
| Phase 1 — Authentication | Complete | Register/login/guest/me/logout, bearer auth, ownership |
| Phase 2 — Source ingestion | Complete | URL validation, SSRF-safe fetch, HTML/PDF/text extraction, chunks |
| Phase 3 — Claim extraction | Complete | Atomic claims, deterministic citation mapping, validation |
| Phase 4 — Benchmark retrieval | Complete | `/agent-search/find|inspect|open` contract + hardening |
| Phase 5 — Citation verification | Complete | Evidence retrieval/matching, quote validation, verdicts, reports |
| Phase 6 — Research a question | Complete | Tavily search, ingestion, cited draft, verification reuse |
| Phase 7 — History & reports | Complete | Verification/research history, detail, delete |
| Phase 8 — Product integration | Complete (repo scope) | Unified workspace flows; docs/config/deployment files present |

### Known limitations

- Live LLM/search quality depends on configured providers and external availability.
- Research relevance filtering is conservative and heuristic; it reduces obvious irrelevant sources but does not guarantee perfect source quality.
- Confidence values shown in UI are model-reported (not calibrated probabilities).
- Benchmark `find` ranking is provider-order/light local rerank behavior as implemented; not a full semantic retrieval system.
- No embeddings/vector index.

## Hackathon positioning

VERITRACE addresses Problem Statement 2 by making citation trust auditable:

- Verifies **individual claims**, not just whole answers.
- Preserves claim-to-citation mapping.
- Shows evidence passages and validates quotes against extracted source text.
- Separates `CONTRADICTED`, `UNSUPPORTED`, and `INSUFFICIENT_EVIDENCE`.
- Makes research provenance visible (cited vs retrieved sources).

## Documentation

- [Architecture](docs/architecture.md)
- [Backend README](backend/README.md)
- [Frontend README](frontend/README.md)
