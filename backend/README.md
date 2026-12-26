# VERITRACE Backend

FastAPI backend for VERITRACE. It handles authentication, source ingestion, claim extraction, citation verification, research mode, and benchmark retrieval endpoints.

## Stack

- Python 3.13+
- FastAPI + Pydantic
- PostgreSQL + SQLAlchemy (async) + Alembic
- Gemini provider (structured LLM calls)
- Tavily provider (web search)

## Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"
cp .env.example .env
```

Set `JWT_SECRET_KEY` in `.env` (e.g. `openssl rand -hex 32`). Configure PostgreSQL via `DATABASE_URL`.

Run migrations and start API:

```bash
alembic upgrade head
uvicorn app.main:app --reload
```

- API: http://localhost:8000/
- Docs: http://localhost:8000/docs
- Health: http://localhost:8000/api/v1/health

## Environment

Use [`.env.example`](.env.example) as the source of truth. Key variables:

- `DATABASE_URL` — PostgreSQL connection.
- `JWT_SECRET_KEY` — required for real auth.
- `GEMINI_API_KEY` — backend-only; required for live claim extraction/verification/research drafting.
- `TAVILY_API_KEY` — backend-only; required for live research/benchmark search.
- `CORS_ORIGINS` — frontend origins (defaults include Vite dev/preview).

Do not commit `.env` or real credentials.

## API groups

- `/api/v1/auth` — register, login, guest, me, logout.
- `/api/v1/sources` — submit/list/get ingested sources.
- `/api/v1/answers` — submit/list/get extracted-claim answers.
- `/api/v1/verifications` — create/list/get/delete verification reports.
- `/api/v1/research` — create/list/get/delete research sessions.
- `/api/v1/health`, `/api/v1/health/ready` — liveness/readiness.
- `/agent-search/find|inspect|open` — benchmark retrieval contract.

See root [README](../README.md) and [docs/architecture.md](../docs/architecture.md).

## Project layout

```text
backend/app/
  api/            # v1 and benchmark endpoints
  core/           # config/auth/logging/errors
  db/             # SQLAlchemy base/session
  models/         # ORM models
  providers/      # Gemini/Tavily adapters
  schemas/        # Pydantic schemas
  services/       # ingestion/extraction/verification/research logic
```

## Security notes

- SSRF-guarded URL validation/fetching for source ingestion and benchmark open.
- Prompt-injection-aware prompts; model outputs validated.
- Quote grounding/validation before evidence is accepted.
- Provider keys are backend-only; safe error messages/codes returned.
- Auth tokens are bearer JWTs; session tokens hashed in DB.

## Tests and quality

```bash
source .venv/bin/activate
ruff check app tests
ruff format --check app tests
mypy app
pytest -q
```

DB integration tests (opt-in, isolated test DB only):

```bash
RUN_DB_TESTS=1 TEST_DATABASE_URL=postgresql+asyncpg://<user>:<pass>@localhost:5432/<test_db> pytest -q tests/integration
```

The integration harness refuses unsafe DB names (including `veritrace`).

## Troubleshooting

- `provider_not_configured`: set `GEMINI_API_KEY` / `TAVILY_API_KEY` in `backend/.env`.
- `provider_model_unavailable`: set `LLM_MODEL` to a model available for your Gemini key/project.
- DB connection errors: confirm PostgreSQL is running and `DATABASE_URL` is correct.
- CORS errors: add frontend origin to `CORS_ORIGINS`.
