# ContractGuard AI Implementation Plan

This plan records implemented behavior and separates it from remaining production work. Run the listed checks when changing the corresponding milestone; do not treat provider mocks or local development services as production verification.

## Milestone 1 — Foundation and local runtime (implemented)

Repository structure, environment configuration, Alembic migrations, FastAPI health endpoints, React/Vite shell, and Docker Compose PostgreSQL/pgvector service are in place. Local startup instructions are in `README.md`.

## Milestone 2 — Identity, roles, and audit (implemented)

Human sign-in uses JWT sessions with `ADMIN` and `REVIEWER` roles. Administrators can manage users and machine API clients. API clients have hashed secrets, scopes, rotation/revocation, and client-credentials JWT exchange for Swagger integrations. Audit events record security-sensitive administration and review decisions. The development bootstrap must be explicitly enabled and then disabled after first admin creation.

## Milestone 3 — Company Playbook (implemented)

Administrators create playbooks, upload immutable PDF/DOCX/Markdown/TXT versions, extract content, inspect rules, activate/deactivate versions, and download sources. Reviewers can view active playbooks. Private uploads are stored under `backend/storage/` locally; scanned-PDF OCR is not available.

## Milestone 4 — Extraction and indexing (implemented; production embedding remains)

Text extraction preserves page/section provenance and creates policy chunks with version-scoped embeddings. Development hash embeddings are non-semantic. OpenAI embeddings can be configured; after changing embedding providers, re-extract a suitable unpinned version so vectors match the configured provider.

## Milestone 5 — Contract intake (implemented)

Users upload and process PDF/DOCX/Markdown/TXT contracts. Clause segmentation stores ordered text, page metadata, and heuristic topic labels. Reviews pin an active, extracted playbook version. Extracted clauses are used in comparisons without a separate expanded clause list in the contract card.

## Milestone 6 — Retrieval and evaluation (implemented; ongoing quality work)

The backend retrieves against the review's pinned version, validates provider output, and records cited evidence, source metadata, confidence, provider, prompt, and schema versions. OpenAI evaluation requests a short exact excerpt relevant to each difference, preferring one numbered list item over unrelated neighboring items. The backend validates the excerpt against retrieved source text. The development provider returns `UNASSESSED`; re-evaluation creates a new review to preserve the previous evidence snapshot. OpenAI requests contain contract and playbook text.

## Milestone 7 — Review decisions and history (implemented)

In Contract Review, users expand review details in place. Each finding pairs the evaluated contract clause with the relevant playbook excerpt and has its own action panel for accepting, rejecting, editing a recommendation, or requesting legal review. A separate green final-decision panel records approved, approved-with-changes, rejected, or escalated outcomes. Final approval locks both decision levels and changes contract status to **Completed**. Review History is read-only; only administrators can delete archived reviews, with confirmation and audit logging.

## Milestone 8 — Release hardening (remaining)

Plan end-to-end and authorization coverage, malware scanning, OCR, rate limiting, durable background jobs, operational observability, retention controls, backup/restore, deployment documentation, and legal stakeholder review. Validate provider quality with representative, non-confidential evaluation examples before production use.

## Verification commands

From `backend`, run `.\.venv\Scripts\python.exe -m pytest` and apply migrations with `.\.venv\Scripts\python.exe -m alembic upgrade head` against PostgreSQL/pgvector. From `frontend`, run `npm.cmd test`, `npm.cmd run typecheck`, and `npm.cmd run build`. Include exact results and any limitations in change reviews.
