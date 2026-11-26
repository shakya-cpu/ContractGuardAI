# Repository Guidelines

## Project Structure

ContractGuard AI has a React, TypeScript, and Vite frontend in `frontend/src/`, a FastAPI backend in `backend/app/`, backend tests in `backend/tests/`, PostgreSQL/pgvector setup in `infra/`, and product documentation in `docs/`. Frontend features are grouped under `frontend/src/features/` (dashboard, playbooks, contracts); shared API types and requests live in `frontend/src/api/`. Backend routes, models, schemas, and services are separated under `backend/app/`.

## Local Development

- Start PostgreSQL/pgvector: `docker compose -f infra/docker-compose.yml up -d db` (or use the repository's WSL instructions in `README.md`).
- From `backend`, install dependencies with `python -m venv .venv` and `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
- Apply migrations from `backend`: `.\.venv\Scripts\python.exe -m alembic upgrade head`.
- Run the API from `backend`: `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`.
- From `frontend`, install with `npm.cmd install` and run `npm.cmd run dev`.
- Checks: backend `.\.venv\Scripts\python.exe -m pytest`; frontend `npm.cmd test`, `npm.cmd run typecheck`, and `npm.cmd run build`.

## Code and UI Conventions

Use `PascalCase` for React components and Python classes, `camelCase` for TypeScript values, and `snake_case` for Python modules and functions. Keep API contracts in typed frontend API modules and Pydantic backend schemas. Follow existing component and CSS patterns; preserve accessible labels, loading/error states, responsive layouts, and both light and dark themes. Keep review decisions in Contract Review; Review History is read-only except for administrator deletion.

## Testing

Add or update focused tests in `frontend/src/**/*.test.tsx` (Vitest and Testing Library) and `backend/tests/` (pytest). Cover permissions, audit behavior, provider evidence validation, decision locking, and the UI state affected by a change. No coverage threshold or formatter is configured.

## Commits and Pull Requests

Use concise imperative commit subjects, such as `Clarify playbook evidence excerpts`. PRs should summarize behavior changes, link related issues, list verification commands/results, note limitations, and include screenshots for visible UI changes.

## Security and Configuration

Copy `.env.example` to `.env`; keep secrets, uploads, and generated credentials out of Git. API keys stay in backend configuration, never `VITE_*` variables. Treat uploaded content as untrusted data, validate AI evidence against retrieved source, enforce authorization server-side, and retain audit events for decisions and administrative deletion.
