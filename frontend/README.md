# VERITRACE Frontend

React + TypeScript + Vite frontend for VERITRACE. It provides the landing page, authentication screens, and the workspace for verification, research, and history.

## Stack

- React 19
- TypeScript
- Vite
- Tailwind CSS 4
- React Router
- TanStack Query
- Axios

## Setup

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Default dev URL: http://localhost:5173

Set `VITE_API_BASE_URL` in `.env` to the backend base URL (default: `http://localhost:8000`).

## Scripts

```bash
npm run dev        # start dev server
npm run build      # typecheck + production build
npm run preview    # preview production build
npm run typecheck  # TypeScript project check
npm run lint       # oxlint
npm run test       # Vitest run
```

## Routes

- `/` — landing page
- `/login` — sign in
- `/register` — create account
- `/workspace` — verify an existing answer
- `/workspace/research` — research a question
- `/workspace/history` — verification/research history

Protected routes require an authenticated session (including guest session).

## Structure

```text
frontend/src/
  auth/         # auth provider/context
  components/   # layout, auth guards, workspace UIs
  lib/          # API client and helpers
  pages/        # route-level pages
  types/        # shared TypeScript types
```

## API integration

The frontend uses `VITE_API_BASE_URL` and sends bearer tokens for authenticated API requests. Backend endpoints are under `/api/v1/*` (see root [README](../README.md)).

## Notes

- "Model-reported confidence" is displayed as reported by the model (not calibrated probability).
- Research sources are shown as cited vs retrieved (not cited) when available.
- Do not put real secrets in frontend env files.
