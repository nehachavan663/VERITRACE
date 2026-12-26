# VERITRACE — Architecture Notes

This document records the approved technical direction and the guardrails that later
phases must implement. It is a design reference, not a description of finished features.
Phase 1 (database and authentication) is implemented; later-phase sections describe the
required behavior for work that is still pending.

## Approved decisions

| Area | Decision |
|---|---|
| LLM | Gemini Flash |
| Web search | Tavily |
| Authentication | Guest mode + email/password |
| Evidence retrieval | PostgreSQL full-text search first; embeddings optional later |
| Deployment | Vercel (frontend) + Render (API) + Neon (PostgreSQL) |
| Local orchestration | Docker Compose (optional; native tools also supported) |

## Component map

```
VERITRACE frontend (React + Vite)
        │  REST /api/v1 (Axios + TanStack Query)
        ▼
FastAPI API ──► Run orchestrator (background stages, persisted progress)
        │
        ├──► Research pipeline (Mode 2 only): search → fetch → extract → cited draft
        │
        └──► Verification engine (shared by both modes)
                 sources → chunks → claims → evidence → verdicts → report
        │
        ├──► Provider adapters (LLM, search, embeddings) chosen by environment variables
        └──► PostgreSQL (users, sessions; later runs, sources, claims, evidence, verdicts, reports)
```

Product anchor: ProDuck Hackathon Problem Statement 2 — **“The link doesn't back the
claim.”** Authentication and the workspace exist to protect and contextualize verification;
they must never replace citation verification as the product's central capability.

Mode 1 sends a user-supplied answer and URLs directly to the verification engine.
Mode 2 first creates a cited draft, then feeds that draft and its collected sources into
the same engine. Verification logic must never be forked per mode.

## Authentication and session model (Phase 1)

| Component | Implementation | Responsibility |
|---|---|---|
| `users` table | `app/models/user.py`, migration `0002_auth` | Registered accounts and guest identities. Unique lowercase email; guests have no email/password. Check constraints enforce the invariant. |
| `user_sessions` table | `app/models/user_session.py`, migration `0002_auth` | Server-side session records with `expires_at` and nullable `revoked_at`; `user_id` FK cascades on delete. |
| Password hashing | `app/core/security.py` (`pwdlib[argon2]`) | Argon2id hashes; unknown-email logins run a dummy verification to reduce timing-based account enumeration. |
| Access tokens | `app/core/security.py` (PyJWT) | HS256 JWTs carrying `sub`, `sid`, `type="access"`, `iss="veritrace-api"`, `aud="veritrace-web"`, `iat`, `exp`. |
| Request auth | `app/api/dependencies.py` | Validates signature and claims, loads the session row, and rejects expired or revoked sessions. Resolves the current user/session for route handlers. |
| Auth service | `app/services/auth.py` | Registration, login, guest creation, session issuance, and revocation. Revocation uses PostgreSQL's clock so constraints remain valid under host clock drift. |
| Auth API | `app/api/v1/endpoints/auth.py` | `register`, `login`, `guest`, `me`, `logout`. Duplicate email returns `409`; invalid credentials `401`; logout `204`. |
| Client session | `frontend/src/auth/AuthProvider.tsx`, `lib/authStorage.ts` | Stores the bearer token in `sessionStorage` (per tab), restores via `/auth/me`, clears on sign-out, and exposes account state to route guards and navigation. |
| Route protection | `frontend/src/components/auth/RouteGuards.tsx`, `App.tsx` | `/login` and `/register` redirect authenticated users; `/workspace` requires authentication and returns anonymous visitors to `/login` with their intended destination. |
| Ownership checks | `app/api/dependencies.py` and future resource queries | Protected handlers derive the user from the verified session; later resources must scope every query by that user ID rather than trusting client-supplied ownership. |

Session lifetimes default to 12 hours for registered accounts and 7 days for guest identities
(configurable). Tokens are never persisted in PostgreSQL; revoking the session row
invalidates an otherwise unexpired JWT on the next request. CORS is restricted to configured
origins, auth logging records only IDs, and no password, hash, or token is logged.

## Verification rules

### Verdict labels

| Label | Meaning |
|---|---|
| `SUPPORTED` | A passage from a source explicitly entails the claim. |
| `CONTRADICTED` | A passage explicitly asserts something incompatible with the claim. |
| `UNSUPPORTED` | Sources were readable and searched, but no passage establishes the claim. |
| `INSUFFICIENT_EVIDENCE` | The source could not be read, or the evidence is too ambiguous to decide. |

`UNSUPPORTED` and `INSUFFICIENT_EVIDENCE` must stay distinct in the database, API,
scoring, and UI. A claim about an inaccessible page is not the same as a claim that
readable sources simply do not support.

### Guardrails

- **Citation mapping is preserved.** Every extracted claim stores the citation markers /
  source URLs the original answer attached to it. Verification may search all sources,
  but it reports whether the evidence was found in the cited source, another source, or
  nowhere (`CORRECTLY_CITED`, `MISCITED`, `UNCITED`, `BROKEN_CITATION`).
- **Credibility is context, not proof.** Domain tier, TLS, and publication freshness are
  displayed as signals. They must never substitute for a supporting passage.
- **Writer and verifier are separate AI operations.** Mode 2 generates the answer in one
  call, then a separately prompted verifier judges claims against retrieved passages. The
  verifier does not see or defend the writer's reasoning.
- **Quotes are checked programmatically.** Evidence quotes must appear verbatim in the
  supplied passage (after whitespace normalization); otherwise the quote is rejected and
  confidence is downgraded.
- **Prompt injection is treated as hostile input.** Fetched page text is untrusted data:
  wrap it in explicit delimiters, state that instructions inside it must be ignored, strip
  hidden/script content during extraction, constrain LLM output with strict JSON schemas,
  and never let source content invoke tools or change the pipeline.
- **URL fetching is SSRF-safe.** Only `http`/`https`; resolve DNS and reject loopback,
  private, link-local, and cloud-metadata addresses before connecting and after every
  redirect; enforce redirect, timeout, and response-size limits.
- **Provider adapters are modular.** LLM, search, and embedding providers sit behind small
  interfaces and are selected through environment variables. Approved defaults are Gemini
  Flash and Tavily, not hard dependencies.

## In-process background jobs — limitations

Long-running work (Mode 2 research and multi-claim verification) will begin with
in-process asyncio tasks inside the FastAPI process. This is acceptable for a hackathon
single-instance deployment, but it has known limits:

| Limitation | Consequence | Mitigation for the MVP |
|---|---|---|
| Process memory is the queue | Scale the Render service beyond one instance and tasks are not coordinated | Run exactly one API instance while using in-process jobs |
| No durability | A restart, deploy, crash, or free-tier spin-down loses in-flight work | Persist run stage/status in PostgreSQL; mark interrupted runs `FAILED`/`PARTIAL` on startup and offer retry (Phase 7) |
| No cross-process backpressure | Each process enforces its own concurrency limits | Cap claim/source counts and use a per-process semaphore; add per-user rate limits at the API edge |
| Cold starts | Render free instances sleep when idle; the first request and job are slower | Show honest progress states in the UI; document the cold start |
| Not serverless-compatible | Vercel functions are not a home for long background jobs | Keep the API on Render's long-running container; Vercel hosts only the static frontend |

**Upgrade path:** move run execution to a dedicated worker consuming a durable queue
(ARQ + Redis or equivalent), keep the same orchestrator stages, and make stage handlers
idempotent using persisted run/source/claim records. No public API or UI contract needs to
change for that migration.

## Deployment topology

- **Vercel** serves the built React SPA (`frontend/vercel.json` provides SPA rewrites).
- **Render** runs the API container (`render.yaml` or manual Docker deploy). The container
  applies Alembic migrations on start and serves on `$PORT`.
- **Neon** hosts PostgreSQL. Its libpq-style URL (`postgresql://…?sslmode=require`) is
  normalized by `app.core.config` to the `asyncpg` driver; `sslmode` is translated to
  `ssl` and unsupported `channel_binding` is dropped while TLS remains required.
- Browser→API calls are governed by `CORS_ORIGINS`, which must include the exact Vercel
  deployment origin. `JWT_SECRET_KEY` must be set as a Render secret (`sync: false` in
  `render.yaml`); rotate it to invalidate all outstanding tokens immediately.

See the root `README.md` for setup, testing, and deployment steps.
