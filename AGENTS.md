# VERITRACE — Agent and editor instructions

## Ground rules

- Work one phase at a time. Stop at the end of the current phase and report results.
- Never hardcode API keys, passwords, or provider credentials. Use environment variables.
- Keep provider integrations behind interfaces in `backend/app/providers`; Gemini Flash and
  Tavily are the approved defaults, but they must remain replaceable through configuration.
- Both product modes must reuse the single verification engine. Do not duplicate verification logic.
- Writer and verifier are separate AI operations with separate prompts.

## Approved product rules

- Preserve each claim's original citation mapping (which source URLs the answer attributed to it).
- Verdict labels: `SUPPORTED`, `CONTRADICTED`, `UNSUPPORTED`, `INSUFFICIENT_EVIDENCE`.
  `UNSUPPORTED` means readable sources were searched but none establishes the claim.
  `INSUFFICIENT_EVIDENCE` means the source could not be read, or evidence is too ambiguous to decide.
- Source credibility/freshness is context only. Never treat it as proof a claim is true.
- Prompt-injection defenses and SSRF-safe URL fetching are required, not optional.

## Commands

Backend (from `backend/`, using `.venv`):

```bash
ruff check . && ruff format --check . && mypy app tests && pytest -q
```

Frontend (from `frontend/`):

```bash
npm run typecheck && npm run lint && npm test && npm run build
```

See `README.md` and `docs/architecture.md` for setup, decisions, and known limitations.
