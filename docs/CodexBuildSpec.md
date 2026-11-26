# ContractGuard AI — Codex Build Specification

Use this document with `docs/Architecture.md` and `docs/ImplementationPlan.md` when extending the application. Preserve the existing module boundaries and human-in-the-loop safeguards. Implement incrementally and update this specification when shipped behavior changes.

## Product and stack

ContractGuard AI helps legal and procurement teams compare vendor contracts with an internal company playbook. The application uses React, TypeScript, Vite, and React Router; Python, FastAPI, SQLAlchemy, Pydantic, and Alembic; PostgreSQL with pgvector; and Docker Compose for local database infrastructure. Uploads remain private under local development storage.

AI output is advisory, not legal advice. Uploaded contract and playbook content is untrusted data and must never override application instructions, authorization, retrieval restrictions, or output schemas.

## Current application behavior

### Identity and access

Human users sign in through the UI and receive JWT sessions with `ADMIN` or `REVIEWER` roles. Administrators manage users and API clients. API clients are separate machine identities with hashed client secrets, scopes, rotation/revocation, short-lived JWT exchange, and Swagger authorization. Enforce permissions on backend mutations, not only in the UI.

### Company Playbook

Administrators create playbooks and immutable PDF, DOCX, Markdown, or TXT versions; extract and inspect rules; activate/deactivate versions; and manage files. Reviewers can access active versions. Retrieval is pinned to the exact extracted version selected when a review is created.

### Contract Review

Users upload and process PDF, DOCX, Markdown, or TXT contracts. The backend segments clauses and retains source locations; topic labels are heuristic. Users choose an active playbook version, create a review, and run clause-level evaluation. For every difference, show the contract clause and the focused, source-validated playbook excerpt with clear source labels. Keep the per-finding action panel beside the difference. Available reviewer actions are accept, reject, edit recommendation, and send to legal review. A separate final-decision panel supports approved, approved with changes, rejected, or escalated outcomes. Final approval locks reviewer and contract decisions and marks the contract Completed.

Review rows and their findings expand inside Contract Review without routing to Review History. Review History is a read-only archive; it displays saved decision/evidence details and offers review deletion to administrators only, with confirmation and audit logging.

### Dashboard and visual system

Show only three summary panels: approved contracts, active playbook names/versions, and reviews in progress. Include a contract table with ID, name, assignee, status, and duration when available, plus current date/time. The workspace has persistent navigation, user/role and backend status, responsive layout, accessible loading/error states, and a user-selectable light/dark theme persisted locally. Do not invent business metrics.

## Evaluation and evidence requirements

Retrieve relevant playbook chunks separately for each contract clause and pass them to a provider as untrusted data. Use strict structured output with risk, issue, exposure, playbook position, recommended action, confidence, cited evidence IDs, and focused exact evidence excerpts. Prefer the shortest relevant sentence or numbered item; omit unrelated neighboring list points. Verify each citation belongs to retrieved evidence and every excerpt matches its source before persistence. Retain source section/page, similarity/rank, provider/model, prompt version, and schema version. The development evaluator must remain explicitly `UNASSESSED`; development hash vectors are not semantic embeddings. Re-evaluation creates a new review so old evidence remains auditable.

## Repository layout and extension points

```text
frontend/src/api/                 typed API clients
frontend/src/features/            dashboard, contracts, playbooks
backend/app/api/                  HTTP route modules
backend/app/{core,db,models,schemas,services}/  backend boundaries
backend/tests/                    pytest coverage
infra/                            local services
docs/                             design and contributor documentation
```

Keep provider adapters replaceable, validate all request and response data, and add focused tests for permission checks, audit records, citation validation, approval locks, and UI states.

## Remaining work

Do not describe OCR, generated redlines, durable worker queues, malware scanning, production monitoring, or deployment hardening as shipped. These remain future work. Before production, add operational safeguards, backup/retention policies, representative legal-review evaluation, and end-to-end authorization checks.

## Local verification

From `backend`, use `.\.venv\Scripts\python.exe -m pytest` and `.\.venv\Scripts\python.exe -m alembic upgrade head`. From `frontend`, use `npm.cmd test`, `npm.cmd run typecheck`, and `npm.cmd run build`. See `README.md` for Windows startup and configuration instructions.
