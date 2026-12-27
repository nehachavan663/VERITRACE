# VERITRACE

**VERITRACE (AI-powered Research and Citation Verification Engine)** is a full-stack web application built for **Hack the Flame 2.0, Track 1 – TryProduck, Problem Statement 2: “The link doesn’t back the claim.”**

VERITRACE helps users trust AI-generated answers by verifying claims at the **claim level**. Instead of giving a single confidence score for a whole answer, it extracts atomic factual claims, maps them to cited sources, fetches and reads those sources, validates quoted evidence against extracted source text, and returns a per-claim verdict with evidence.

---

## Table of contents

- [Problem statement](#problem-statement)
- [Proposed solution](#proposed-solution)
- [How VERITRACE works](#how-veritrace-works)
- [Architecture](#architecture)
- [Implemented features](#implemented-features)
- [Benchmark (TryProduck Flame contract)](#benchmark-tryproduck-flame-contract)
- [Technical decisions](#technical-decisions)
- [Implementation status](#implementation-status)
- [Testing and quality](#testing-and-quality)
- [Setup and execution](#setup-and-execution)
- [Environment variables](#environment-variables)
- [API reference](#api-reference)
- [Project structure](#project-structure)
- [Security, reliability, and evidence safeguards](#security-reliability-and-evidence-safeguards)
- [Current limitations](#current-limitations)
- [Future roadmap](#future-roadmap)
- [Hackathon presentation summary](#hackathon-presentation-summary)
- [Documentation map](#documentation-map)

---

## Problem statement

AI systems often generate plausible answers with citations that do not actually support the claim. A URL can be irrelevant, outdated, inaccessible, paywalled, or only loosely related. A citation can also point to a real page while the specific claim is unsupported or contradicted by that page.

Ordinary AI citations are insufficient because:

- A link is not the same as evidence.
- A whole-answer confidence score hides which claim failed.
- Some claims are supported while others in the same answer are not.
- A page may mention a topic without supporting the exact factual statement.
- A source can be unreadable (blocked, timeout, scanned PDF, login wall), which is different from being unsupportive.

## Proposed solution

VERITRACE verifies the relationship between **a claim** and **its cited evidence**.

For each claim it records:

- the claim text and citation mapping,
- the source(s) it was checked against,
- evidence passages/quotes (when available),
- whether the quote is validated against extracted source text,
- a verdict: `SUPPORTED`, `CONTRADICTED`, `UNSUPPORTED`, or `INSUFFICIENT_EVIDENCE`,
- a model-reported confidence value (shown as model-reported, not calibrated probability),
- a short explanation.

This makes failures visible and auditable instead of hiding them behind one answer-level score.

---

## How VERITRACE works

VERITRACE supports two main workflows.

### A. Verify an existing AI-generated answer

```mermaid
flowchart TD
    A[User submits answer text + optional citation URLs] --> B[Claim extraction]
    B --> C[Atomic claims + deterministic citation mapping]
    C --> D[Source ingestion / reuse]
    D --> E[Fetch + SSRF checks + extraction + chunking]
    E --> F[Evidence retrieval per claim]
    F --> G[LLM verification with structured JSON]
    G --> H[Quote validation against extracted passage]
    H --> I[Per-claim verdict + explanation]
    I --> J[Verification report stored in PostgreSQL]
    J --> K[Frontend report / history view]
```

**Step by step**

1. **User input** — The user pastes an AI-generated answer and may provide citation URLs. The frontend calls `POST /api/v1/verifications`.
2. **Claim extraction** — `claim_extraction`/`claim_engine` uses the configured LLM provider (Gemini) to split the answer into atomic factual claims and non-verifiable statements. Claims are validated (grounding, no URLs/citation markers inside claim text, sentence mapping).
3. **Citation mapping** — Deterministic parsing (`citation_mapping`) preserves original citation markers and maps claims to cited URLs/markers. Uncited claims remain uncited.
4. **Source ingestion** — `source_ingestion` normalizes URLs, checks SSRF safety, fetches pages/PDFs, extracts readable text, chunks it, and stores source records. Existing usable sources can be reused.
5. **Evidence retrieval** — `verification_engine` selects relevant chunks/passages for each claim (token-overlap ranking) from cited/readable sources.
6. **LLM verification** — The verifier LLM receives the claim and evidence passages only (structured prompt/schema) and returns verdict/confidence/explanation/evidence refs.
7. **Quote validation** — Any quoted evidence must be an exact excerpt from the provided passage text. If a support/contradiction verdict has no verifiable quote, it is downgraded to `INSUFFICIENT_EVIDENCE`.
8. **Verdict/report** — Per-claim results are stored (`verification_sessions`, `claim_verifications`, `evidence_passages`) and returned to the UI.

### B. Research a new question

```mermaid
flowchart TD
    Q[User asks a question] --> S[Tavily search]
    S --> F1[Normalize + dedupe + fixture/obvious-irrelevant URL filter]
    F1 --> I[SSRF-safe source ingestion]
    I --> F2[Conservative relevance filter using title/snippet/extracted text]
    F2 --> D[Gemini drafts cited answer from ingested excerpts]
    D --> C[Atomic claim extraction]
    C --> V[Existing verification pipeline]
    V --> R[Research session + verification report]
    R --> H[History / report view]
```

**Step by step**

1. **User question** — Frontend calls `POST /api/v1/research`.
2. **Web search** — `research_engine` uses Tavily (`search_provider`) to fetch candidate sources.
3. **Source selection** — URLs are normalized/deduped. Obvious smoke/harness/fixture URLs and obvious irrelevant dataset-viewer URLs are filtered before ingestion. No domain authority is used as proof.
4. **Source ingestion** — Selected URLs go through the same SSRF-safe ingestion/extraction pipeline.
5. **Relevance filtering** — A conservative lexical relevance check compares question terms against title/snippet/extracted content. If extracted content is substantial, content is prioritized (reduces misleading-title acceptance). If no usable relevant sources remain, research fails honestly.
6. **Draft generation** — Gemini generates a cautious cited draft from ingested excerpts (structured JSON). Citation markers like `[1]` refer to ingested sources.
7. **Claim extraction + verification** — The draft is passed to the existing verification engine (no separate verification logic). Claims are extracted, mapped, evidence-checked, and verdicted.
8. **Report** — Research session stores question, search results, source URLs, draft, linked verification session, status/error. UI shows cited vs retrieved sources and claim-by-claim verification.

---

## Architecture

### High-level system diagram

```mermaid
flowchart LR
    U["User browser"] --> FE["React frontend (TypeScript + Vite)"]
    FE -->|"Bearer JWT + JSON"| API["FastAPI API (/api/v1)"]
    FE -->|"Benchmark contract"| BENCH["Benchmark endpoints (/agent-search/find, /inspect, /open)"]

    API --> AUTH["Authentication and ownership"]
    API --> SRC["Source ingestion"]
    API --> CLAIM["Claim extraction"]
    API --> VER["Verification engine"]
    API --> RES["Research engine"]

    RES --> SEARCH["Tavily search provider"]
    RES --> SRC
    RES --> DRAFT["Gemini draft generation"]
    DRAFT --> GEM["Gemini provider"]
    CLAIM --> GEM
    VER --> GEM

    SRC --> GUARD["URL safety and SSRF protection"]
    GUARD --> FETCH["Fetching (HTTP/PDF)"]
    FETCH --> EXT["Extraction (HTML/PDF/Markdown)"]
    EXT --> CHUNK["Chunking"]

    BENCH --> SEARCH
    BENCH --> GUARD
    BENCH --> FETCH
    BENCH --> EXT

    AUTH --> DB[("PostgreSQL")]
    SRC --> DB
    CLAIM --> DB
    VER --> DB
    RES --> DB
```

### Frontend

- **Stack:** React 19, TypeScript, Vite, Tailwind CSS 4, React Router, TanStack Query, Axios.
- **Responsibilities:** landing/auth screens, verify workspace, research workspace, history/report workspace, API calls, session token handling.
- **Routes:** `/`, `/login`, `/register`, `/workspace`, `/workspace/research`, `/workspace/history` (protected workspace routes).

### Backend

- **Stack:** FastAPI, Pydantic, SQLAlchemy (async), Alembic, PostgreSQL, httpx2.
- **Responsibilities:** REST API, validation, auth, source ingestion, extraction/chunking, claim extraction, verification, research orchestration, benchmark endpoints.
- **Entry point:** `backend/app/main.py` creates the FastAPI app, CORS middleware, `/api/v1` router, and `/agent-search` benchmark router.

### Data layer

- **Database:** PostgreSQL (async via `asyncpg`).
- **Migrations:** Alembic (`backend/alembic/versions`).
- **Main entities:** users, auth sessions, sources, source chunks, answers, claims, verification sessions, claim verifications, evidence passages, research sessions.

### Provider integrations

- **Gemini** (`app/providers/gemini.py`): structured JSON generation for claim extraction, research draft generation, and evidence verification. Backend-only key; bounded retries for transient 429/503; safe error mapping.
- **Tavily** (`app/providers/tavily.py`): web search results for research and benchmark `/find`.

### Benchmark retrieval engine

- **Routes:** `/agent-search/find`, `/agent-search/inspect`, `/agent-search/open`.
- **Purpose:** implement the Flame `agent-search/1` contract.
- **Implementation:** reuses URL normalization/SSRF-safe fetch/extraction where appropriate, adds benchmark-specific slice building, caching, and response shaping.

---

## Implemented features

### Authentication and access

| Feature | Details |
|---|---|
| Registration | `POST /api/v1/auth/register` creates account and returns bearer token. |
| Login | `POST /api/v1/auth/login` validates credentials and returns bearer token. |
| Guest access | `POST /api/v1/auth/guest` creates anonymous session for trial use. |
| Current user | `GET /api/v1/auth/me` returns current user. |
| Logout | `POST /api/v1/auth/logout` revokes current session token. |
| Ownership | Verification/research/source/answer records are user-scoped. |

### Source ingestion

- Submit URL (`POST /api/v1/sources`) for fetch + extraction.
- URL normalization/validation (`source_url.py`).
- SSRF-safe fetch guard (`url_guard.py`, `fetcher.py`).
- HTML/PDF/text extraction (`extractor.py`) and Markdown extraction support.
- Chunking (`chunking.py`) for evidence retrieval.
- Stored source metadata: status, title, domain, canonical/final URL, extracted text, chunks, errors.

### Claim extraction and citation mapping

- LLM extracts atomic claims and non-verifiable statements.
- Deterministic validation rejects malformed/ungrounded output.
- Citation markers/URLs are mapped to claims; original citation mapping is preserved.
- Conservative near-duplicate dedupe removes only clearly redundant same-sentence subsets while keeping distinct numbers/entities/time facts.

### Verification and evidence

- Reuses extracted sources/chunks.
- Retrieves relevant evidence passages per claim.
- LLM returns structured verdict decision.
- Quote validation requires evidence quotes to come from retrieved passage text.
- Support/contradiction without verifiable quote is downgraded to insufficient evidence.
- Verdicts:
  - `SUPPORTED` — cited evidence supports the claim.
  - `CONTRADICTED` — cited evidence conflicts with the claim.
  - `UNSUPPORTED` — readable cited evidence was checked but does not support the claim.
  - `INSUFFICIENT_EVIDENCE` — source unreadable/incomplete/missing, or evidence too ambiguous.

### Research mode

- Search via Tavily.
- Filter obvious fixture/irrelevant URLs and conservatively relevance-filter ingested sources.
- Generate cited draft via Gemini from ingested excerpts.
- Verify generated draft using the same verification engine.
- Store research session and linked verification report.

### History and reports

- Verification history list/detail/delete.
- Research history list/detail/delete.
- UI shows status, errors, cited vs retrieved sources, claim verdicts, evidence, and model-reported confidence.

### Benchmark endpoints

- `POST /agent-search/find` — search results (`agent-search/1`).
- `POST /agent-search/inspect` — slice outline for a URL.
- `POST /agent-search/open` — open a slice by `slice_id`.

Recent benchmark improvements (implemented in code; no new official benchmark score claimed):

- Account-specific cache isolation for benchmark page loads (account fingerprint in cache key; credentials not logged/exposed).
- Locked/paywalled/access-forbidden pages return a safe contract-shaped response with `login_required` warning where appropriate; genuine SSRF blocks remain `blocked`.
- Deterministic `/find` relevance ranking (query/title/snippet/URL overlap + phrase/provider/freshness signals) and conservative spam demotion (no domain blocklists).
- Freshness filtering with explicit undated/malformed-date policy (stale valid dates excluded when `max_age_days` is set; undated/malformed kept but demoted below known-fresh dated results).
- Bounded multi-query retrieval for complex queries (deterministic variants, no LLM expansion, merge/dedupe, domain diversification, provider limits/timeouts preserved).
- Full-document / contiguous coverage slices so extracted content remains addressable within inspect/open limits (semantic slices preserved for navigation/ranking).
- Stable deterministic slice IDs (content/range based); UTF-8-safe chunk boundaries.
- Existing 256 KiB serialized `/open` response-size enforcement preserved.
- Prompt-injection warning detection expanded (instruction/role/prompt-exfiltration/tool-manipulation patterns; raw HTML/Markdown scan plus extracted text) while keeping content as untrusted evidence.
- Verification evidence selection balances chunks across multiple cited sources and dedupes overlapping passages; research mode uses bounded deterministic query variants for complex questions.
- Markdown extraction support, including `.md` URLs served as `application/octet-stream` when safely decodable/readable.
- Table slices preserve markdown table header and separator rows when available.
- Non-table slices avoid ambiguous pipe-row formatting.

---

## Benchmark (TryProduck Flame contract)

### Contract

The benchmark API uses contract `agent-search/1` and the three required endpoints:

| Endpoint | Input | Output |
|---|---|---|
| `POST /agent-search/find` | query (+ optional role/freshness/source/account) | up to 10 results with `url,title,date,trust,why` |
| `POST /agent-search/inspect` | `url`, `query` | `outline` slices (`slice_id,kind,title,tokens`) + warnings |
| `POST /agent-search/open` | `url`, `slice_id` | slice `content`, `date`, warnings |

### Implementation notes

- URL validation/SSRF protections are applied before fetching targets.
- Search uses the configured Tavily provider.
- `/find` applies deterministic local relevance ranking, freshness handling, conservative spam demotion, and bounded multi-query diversification for complex queries (no LLM query expansion).
- Freshness policy: when `max_age_days` is set, valid stale dates are excluded; undated/malformed dates are kept but ranked below known-fresh dated results.
- Inspect builds deterministic addressable slices (semantic + contiguous coverage slices) and returns lightweight metadata.
- Open returns slice content for the requested `slice_id`; large serialized responses are safely trimmed by existing 256 KiB enforcement.
- Page cache is isolated by account fingerprint; locked/paywalled/access-forbidden pages return contract-shaped `login_required` warnings where appropriate.
- Markdown tables keep header and separator rows when present.
- Non-table evidence is returned as readable plain text without pipe-table formatting.
- Approximate outline token counts are treated as estimates (organiser clarification: not grading-critical).

**No benchmark score or successful practice evaluation is claimed in this README.**

---

## Technical decisions

| Decision | Why |
|---|---|
| FastAPI | Async Python API, clear request/response schemas, good fit for I/O-bound fetch/LLM workflows. |
| React + TypeScript | Typed UI for multi-step verification/research/report states. |
| PostgreSQL | Reliable relational storage for users, sessions, claims, evidence, and reports. |
| SQLAlchemy + Alembic | Explicit models and migrations for evolving schema. |
| Gemini | Structured JSON outputs for extraction/drafting/verification with provider abstraction. |
| Tavily | Search provider for research and benchmark find; kept behind an interface. |
| Atomic claims | Makes failures local and explainable; one bad claim does not hide good ones. |
| Conservative verification | Prefers insufficient evidence over fabricated support; quote validation required. |
| Separate verdicts | Distinguishes contradiction, lack of support, and missing/unreadable evidence. |

### Evidence/provenance decisions

- Quote validation blocks unverifiable support/contradiction.
- Source provenance is shown as page evidence; “quoted source mentioned” is shown only when explicit attribution text is present.
- Domain name alone is not treated as authority or proof.
- Research filtering reduces obvious irrelevant/fixture sources but does not claim authority.

---

## Implementation status

| Area | Status | Notes |
|---|---|---|
| FastAPI backend + health endpoints | Fully implemented and tested | `/api/v1/health`, `/api/v1/health/ready`. |
| React/Vite frontend workspace | Fully implemented and tested | Verify, Research, History routes. |
| Auth (register/login/guest/me/logout) | Fully implemented and tested | Bearer token auth, ownership checks. |
| Source ingestion + extraction + chunking | Fully implemented and tested | HTML/PDF/Markdown extraction; SSRF-safe fetch. |
| Atomic claim extraction + citation mapping | Fully implemented and tested | Grounding/validation; conservative dedupe. |
| Claim verification + reports | Fully implemented and tested | Quote validation; 4 verdicts; evidence passages. |
| Research mode (search→draft→verify) | Implemented; external-provider dependent | Needs Tavily + Gemini keys and provider availability. |
| History/reports/delete | Fully implemented and tested | Verification/research sessions. |
| Benchmark `/find,/inspect,/open` | Fully implemented and tested | `agent-search/1` contract; Step 1 account isolation/locked-page warnings, Step 2 deterministic relevance/freshness/spam/multi-query find improvements, Step 3 full-content coverage slices + stable IDs + 256 KiB open enforcement preserved. |
| Gemini retry/error handling | Implemented and tested | Retries transient 429/503 with bounded backoff. |
| Source relevance filtering (P2.1) | Implemented and tested | Conservative lexical/URL-shape filtering. |
| Provenance hints (P2.3) | Implemented and tested | Explicit attribution only; no domain authority inference. |
| DB integration tests | Implemented; opt-in | Require isolated `*test*` DB and `RUN_DB_TESTS=1`. |
| Browser extension workflow | Not implemented | No extension code in repo. |
| Embeddings/vector retrieval | Not implemented | Config reserved; no vector index. |
| Advanced semantic ranking | Partially limited | Lightweight lexical/heuristic scoring; not semantic retrieval. |
| Domain authority scoring | Not implemented (intentional) | Domain reputation is not treated as proof. |
| Public production deployment | Config present, not fully validated here | Render/Vercel/Neon files exist; live deployment not claimed. |

### Known limitations (explicit)

- **Browser extension workflow:** not implemented.
- **Embeddings/vector retrieval:** not implemented.
- **Advanced semantic retrieval/ranking:** limited to lightweight deterministic heuristics (term/phrase overlap, freshness, spam penalties) and provider signals; not a full semantic RAG/retrieval system.
- **Domain authority scoring:** not implemented; the system does not treat domain reputation as factual support.
- **Authenticated private-page login flow:** not implemented; benchmark account context is accepted and used for cache isolation/domain restriction, but credentials are not used to perform a real login flow.
- **Chart/image data extraction:** limited. HTML/PDF/Markdown text is extracted; chart/image visual data (pixels/SVG/canvas) is not semantically interpreted as structured chart data.
- **Public deployment/production validation:** deployment configs exist, but no live production verification is claimed from this audit.
- **Live provider dependence:** research/drafting/LLM verification and benchmark search quality depend on Gemini/Tavily keys and upstream availability/quality.
- **Model-reported confidence:** displayed as model-reported, not calibrated probability.
- **Research source quality:** conservative filtering reduces obvious bad sources but cannot guarantee perfect relevance or authority.

---

## Testing and quality

### Local verified results (this workspace)

| Scope | Command | Result |
|---|---|---|
| Backend full tests | `cd backend && .venv/bin/pytest -q` | 419 passed, 40 skipped, 1 warning |
| Backend lint | `ruff check app tests` | passed |
| Backend format | `ruff format --check app tests` | passed |
| Backend types | `mypy app` | passed |
| Frontend tests | `cd frontend && npm test -- --run` | 43 passed (7 files) |
| Frontend typecheck | `npm run typecheck` | passed |
| Frontend lint | `npm run lint` | passed |
| Frontend build | `npm run build` | passed (chunk-size warning) |

The pytest warning is a pre-existing urllib3/PySocks dependency warning.

### GitHub Actions

CI workflow is defined in `.github/workflows/ci.yml` (backend lint/format/mypy/migrations/tests; frontend typecheck/lint/test/build). This README does not claim a specific remote run result unless verified in GitHub Actions.

### Integration DB tests

Integration tests are safety-guarded:

```bash
RUN_DB_TESTS=1 TEST_DATABASE_URL=postgresql+asyncpg://<user>:<pass>@localhost:5432/<test_db> pytest -q tests/integration
```

The guard refuses the development DB name `veritrace` and requires a test DB name containing `test`.

---

## Setup and execution

### Prerequisites

- Python 3.13+
- Node.js 22.12+
- PostgreSQL (local or Docker)

### 1) Clone and configure env files

```bash
git clone <your-repo-url>
cd veritrace
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

Set `JWT_SECRET_KEY` in `backend/.env` (minimum 32 chars). Example generator:

```bash
openssl rand -hex 32
```

### 2) Start PostgreSQL (Docker option)

```bash
docker compose up -d db
```

Default DB values match `backend/.env.example` (`veritrace` / `veritrace` / localhost:5432 / `veritrace`).

### 3) Backend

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

- API: http://localhost:8000/
- Docs: http://localhost:8000/docs
- Health: http://localhost:8000/api/v1/health

### 4) Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend URL: http://localhost:5173

### 5) Docker full stack (optional)

```bash
docker compose up --build
```

This starts PostgreSQL, backend, and frontend (frontend exposed on port 5173 by default).

---

## Environment variables

Source of truth: [`backend/.env.example`](backend/.env.example) and [`frontend/.env.example`](frontend/.env.example). Never commit real credentials.

### Backend

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection (asyncpg normalized by app). |
| `JWT_SECRET_KEY` | JWT signing secret (required for real auth). |
| `GEMINI_API_KEY` | Gemini key (backend only, required for live LLM flows). |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_TIMEOUT_SECONDS` | LLM provider config. |
| `TAVILY_API_KEY` | Tavily key (backend only, required for live research/search). |
| `SEARCH_PROVIDER`, `TAVILY_*` | Search provider config. |
| `CORS_ORIGINS` | Allowed frontend origins. |
| `SOURCE_*` | Fetch/extraction/chunk limits and timeouts. |
| `CLAIM_MAX_*` | Claim extraction limits. |
| `BENCHMARK_*` | Benchmark timeout/behavior defaults. |

### Frontend

| Variable | Purpose |
|---|---|
| `VITE_API_BASE_URL` | Backend API base URL (default `http://localhost:8000/api/v1`). |
| `VITE_API_DOCS_URL` | Optional docs link. |

---

## API reference

### Auth (`/api/v1/auth`)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/auth/register` | No | Register and return token |
| POST | `/api/v1/auth/login` | No | Login and return token |
| POST | `/api/v1/auth/guest` | No | Guest session token |
| GET | `/api/v1/auth/me` | Yes | Current user |
| POST | `/api/v1/auth/logout` | Yes | Revoke session token |

### Sources (`/api/v1/sources`)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/sources` | Yes | Submit URL for ingestion |
| GET | `/api/v1/sources` | Yes | List owned sources |
| GET | `/api/v1/sources/{source_id}` | Yes | Source detail/chunks |

### Answers / claims (`/api/v1/answers`)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/answers` | Yes | Submit answer for claim extraction |
| GET | `/api/v1/answers` | Yes | List owned answers |
| GET | `/api/v1/answers/{answer_id}` | Yes | Answer detail |
| GET | `/api/v1/answers/{answer_id}/claims/{claim_id}` | Yes | Claim detail |

### Verification (`/api/v1/verifications`)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/verifications` | Yes | Verify answer/citations |
| GET | `/api/v1/verifications` | Yes | List verification history |
| GET | `/api/v1/verifications/by-answer/{answer_id}` | Yes | Latest verification for answer |
| GET | `/api/v1/verifications/{session_id}` | Yes | Verification report |
| DELETE | `/api/v1/verifications/{session_id}` | Yes | Delete owned verification |

### Research (`/api/v1/research`)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/v1/research` | Yes | Research question (search+draft+verify) |
| GET | `/api/v1/research` | Yes | List research sessions |
| GET | `/api/v1/research/{session_id}` | Yes | Research detail/report |
| DELETE | `/api/v1/research/{session_id}` | Yes | Delete owned research session |

### Benchmark (`/agent-search`)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/agent-search/find` | No | Search candidates |
| POST | `/agent-search/inspect` | No | Inspect URL slices |
| POST | `/agent-search/open` | No | Open slice content |

---
"""
open('/tmp/README_part2.md','w').write(part2)
print('ok')
part3 = r"""
## Project structure

```text
veritrace/
├── README.md
├── docker-compose.yml
├── render.yaml
├── .github/workflows/ci.yml
├── docs/
│   └── architecture.md
├── backend/
│   ├── .env.example
│   ├── alembic.ini
│   ├── alembic/versions/          # DB migrations
│   ├── app/
│   │   ├── main.py                # FastAPI app setup
│   │   ├── api/v1/endpoints/      # auth, health, sources, answers, verifications, research
│   │   ├── api/benchmark/         # /agent-search endpoints
│   │   ├── core/                  # config, auth, errors, logging
│   │   ├── db/                    # base/session
│   │   ├── models/                # ORM models
│   │   ├── providers/             # Gemini/Tavily providers
│   │   ├── schemas/               # request/response schemas
│   │   └── services/              # ingestion, extraction, claim engine, verification, research, benchmark
│   └── tests/                     # unit + integration tests
└── frontend/
    ├── .env.example
    ├── vercel.json
    └── src/
        ├── App.tsx                # routes
        ├── auth/                  # auth provider
        ├── components/            # workspaces/layout/auth guards
        ├── lib/                   # API client, source grouping, utils
        ├── pages/                 # landing/login/register/workspace
        └── types/                 # API/UI types
```

---

## Security, reliability, and evidence safeguards

- **SSRF protection:** URL validation and fetch guards block unsafe/internal targets and enforce safe fetch rules.
- **Prompt-injection handling:** user/question/source content is treated as untrusted data in prompts; structured outputs are validated.
- **Quote validation:** evidence quotes must match retrieved passage text; unverifiable support/contradiction is downgraded.
- **Verdict separation:** `UNSUPPORTED` and `INSUFFICIENT_EVIDENCE` are intentionally different.
- **Citation traceability:** original citation mapping and source URLs are preserved through extraction/verification/reporting.
- **Provider safety:** Gemini retries are bounded for transient 429/503; auth/invalid-request/model-unavailable errors are not retried blindly. Errors are surfaced as safe codes/messages.
- **Ownership checks:** history/report/delete operations are scoped to the authenticated user.
- **Secret handling:** API keys are backend env vars only; not exposed in frontend.

---

## Current limitations

- No browser extension.
- No embedding/vector retrieval or advanced semantic reranking (search ranking is deterministic/heuristic).
- No domain authority scoring (by design; not evidence).
- No authenticated private-page login flow (benchmark account context is isolated/restricted, not used for real login).
- Chart/image visual data extraction is limited (text extraction supported; visual chart semantics not extracted).
- Public deployment configs exist, but production deployment was not validated in this audit.
- Research/benchmark search quality depends on Tavily/Gemini availability and source quality.
- Confidence is model-reported, not calibrated.
- Benchmark outline token counts are approximate (not grading-critical per organiser clarification).

---

## Future roadmap

1. Add browser extension capture flow for “verify this answer” from AI chat pages.
2. Add stronger semantic retrieval/reranking (optional embeddings/vector index) while keeping quote validation.
3. Improve research source quality scoring (transparent, evidence-based; not domain-authority-as-proof).
4. Add end-to-end browser tests and deployment smoke checks.
5. Add richer provenance UI (page metadata, extraction timestamps) without guessing original publishers.
6. Calibrate/annotate confidence more clearly or replace with evidence-strength signals.

---

## Hackathon presentation summary

- **Problem statement:** AI citations often do not actually support the claim.
- **Proposed solution:** VERITRACE verifies every claim against real source evidence and shows per-claim verdicts.
- **Key innovation:** claim-level verification with citation mapping, quote validation, and explicit insufficiency/contradiction handling.
- **Main user journey:** paste AI answer (or ask a question) → VERITRACE extracts claims → checks cited sources → shows evidence-backed report.
- **Technical strengths:** async FastAPI backend, typed React UI, PostgreSQL persistence, SSRF-safe ingestion, structured LLM validation, benchmark contract support.
- **Current limitations:** no extension/embeddings/semantic ranking; provider-dependent live research; deployment not fully production-validated.
- **Future scope:** extension, semantic retrieval, stronger source-quality signals, E2E/deploy validation.

---

## Documentation map

- [Architecture notes](docs/architecture.md)
- [Backend README](backend/README.md)
- [Frontend README](frontend/README.md)
- [Backend env template](backend/.env.example)
- [Frontend env template](frontend/.env.example)
"""
open('/tmp/README_part3.md','w').write(part3)
print('ok')
