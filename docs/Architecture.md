# ContractGuard AI Architecture

## Product and safety principles

ContractGuard AI compares individual contract clauses with an immutable, versioned company playbook. It preserves the playbook evidence used by each finding and treats every uploaded document as untrusted data. AI output supports review; people record the reviewer and final contract decisions.

## Repository and runtime

```text
frontend/src/api/                 Typed HTTP clients and data contracts
frontend/src/features/            Dashboard, playbook, and contract workflows
frontend/src/App.tsx              Authentication shell, navigation, theme toggle
backend/app/api/                  FastAPI route modules
backend/app/{core,db,models,schemas,services}/  Configuration through domain services
backend/tests/                    Pytest API and service tests
infra/docker-compose.yml          Local PostgreSQL with pgvector
docs/                             Architecture, build specification, implementation plan
```

React/TypeScript uses React Router and Vite. The browser calls versioned FastAPI endpoints. FastAPI authenticates human users or scoped API clients, validates Pydantic schemas, and uses SQLAlchemy to persist data in PostgreSQL/pgvector. Original uploads are kept in private local storage for development.

## Main data flow

1. An administrator creates a playbook, uploads an immutable PDF/DOCX/Markdown/TXT version, extracts sections and provenance, and activates a successfully extracted version.
2. A user uploads and processes a contract. Text segmentation creates ordered `ContractClause` records with source page and heuristic clause labels.
3. A review pins one active playbook version. Each clause is separately embedded/retrieved against that version and sent to the configured evaluation provider with its evidence as untrusted data.
4. The evaluator returns a structured finding with cited evidence IDs and focused exact excerpts. The backend rejects citations outside the retrieved set and excerpts that do not match their source, and persists the finding and evidence snapshot.
5. In Contract Review, each difference pairs the contract clause with its playbook excerpt and exposes per-finding actions. A separate panel records the final contract outcome. Final approval locks both decision levels and sets contract status to completed.

The development hash embedding is deterministic plumbing, not semantic search. The development evaluation provider explicitly returns `UNASSESSED`; configure OpenAI embedding and evaluation providers before relying on semantic matches or generated conclusions. When OpenAI is selected, contract clauses and retrieved playbook passages are sent to the provider.

## Workspace behavior

The Dashboard has three summary panels (approved contracts, active playbook titles, and reviews in progress), a date/time display, and a contract table. The persistent sidebar navigates Dashboard, Company Playbook, Contract Review, and Review History. Light/dark theme preference is stored locally. Contract Review expands review details in place, displays each difference in a two-column card (analysis and action), and keeps all decision entry there. Review History is a read-only archive; administrators may delete a review, with confirmation and an audit event.

## Identity, authorization, and core entities

Human users authenticate with expiring JWT sessions and have `ADMIN` or `REVIEWER` roles. API clients use independent client ID/secret credentials, scoped short-lived JWTs, and admin-managed rotation/revocation. Backend checks protect every mutation. Core entities include `User`, `ApiClient`, `Playbook`, `PlaybookVersion`, `PolicyRule`, `PolicyChunk`, `Contract`, `ContractClause`, `Review`, `Finding`, `RetrievedEvidence`, and `AuditEvent`. Reviews retain their pinned playbook version and schema/prompt/provider metadata.

## API areas

Routes are under `/api/v1`: `/auth`, `/users`, `/api-clients`, `/audit/events`, `/playbooks`, `/contracts`, `/reviews`, `/findings`, and `/health`. Decisions use `PATCH /contracts/{id}/decision` and `PATCH /findings/{id}/decision`; review deletion is `DELETE /reviews/{id}` and admin-only. Swagger is served at `/docs` in local development.

## Current boundaries

PDF/DOCX/Markdown/TXT text extraction is supported; scanned-PDF OCR, durable job queues, redline generation, production observability, and deployment hardening remain future work. Clause labels use keyword heuristics and require human review. Keep provider interfaces separate from domain logic and keep retrieved/uploaded text outside system instructions.
