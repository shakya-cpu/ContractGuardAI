# ContractGuard AI

ContractGuard AI is a human-in-the-loop workspace for comparing vendor contracts with an internal company playbook. It supports administrator and reviewer accounts, private document storage, clause extraction, playbook-pinned reviews, evidence-backed findings, reviewer decisions, and a read-only review archive with administrator deletion. AI findings are advisory; authorized humans make the decisions.

## Run locally (Windows PowerShell)

1. Copy `.env.example` to `.env`; configure a random `AUTH_SECRET`. For OpenAI analysis, also set `OPENAI_API_KEY`, `EMBEDDING_PROVIDER=openai`, and `EVALUATION_PROVIDER=openai`. Keep the key server-side.
2. Start PostgreSQL with pgvector. With Docker Engine in WSL, from Ubuntu run `cd /mnt/e/Work/ContractGuardAI && sudo docker compose -f infra/docker-compose.yml up -d db`.
3. In a PowerShell terminal:

   ```powershell
   cd E:\Work\ContractGuardAI\backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

4. In another terminal:

   ```powershell
   cd E:\Work\ContractGuardAI\frontend
   npm.cmd install
   npm.cmd run dev
   ```

Open `http://localhost:5173`. The API is at `http://127.0.0.1:8000`; Swagger is at `/docs`. If Docker is unavailable, use a reachable PostgreSQL/pgvector instance and set `DATABASE_URL` accordingly.

## First administrator and sign-in

Human users sign in through the UI with email and password. To create the first local administrator, set `ENABLE_DEV_BOOTSTRAP=true`, `DEV_ADMIN_EMAIL`, a `DEV_ADMIN_PASSWORD` of at least 12 characters, and an independent `DEV_BOOTSTRAP_TOKEN` of at least 32 characters. Restart the API and call `POST /api/v1/auth/dev-bootstrap` with the token in `X-Dev-Bootstrap-Token`. Disable bootstrap after creation. API client credentials are separate machine identities; administrators can create them for integrations and authorize them in Swagger.

## Typical workspace flow

1. As an administrator, open **Company Playbook**, create a playbook, upload a PDF/DOCX/Markdown/TXT version, extract it, inspect extracted rules, and activate the version.
2. In **Contract Review**, upload and process a contract, select an active playbook version, start a review, and run evaluation. Review rows expand in place; each difference shows contract wording beside the focused playbook excerpt and has its own reviewer action panel.
3. Record finding decisions and then the final contract decision in **Contract Review**. Final approval locks decisions and marks the contract **Completed**.
4. Use **Review History** to inspect saved reviews. It is read-only; only administrators can delete a review, with confirmation and audit logging.

OpenAI evaluation returns structured findings, citations, and focused exact excerpts. The backend validates excerpts against retrieved playbook text and stores cited evidence. Existing saved reviews keep their original evidence snapshots; create a new review to capture updated evaluation output. OpenAI requests include contract and playbook content; follow your organization's data-handling rules. Development providers are clearly marked and do not produce legal conclusions. Scanned PDF OCR is not implemented.

## UI and verification

The workspace includes a Dashboard with approved-contract, active-playbook, and in-progress-review panels plus a contract table. The top-bar toggle switches between light and dark themes and remembers the choice locally. Backend checks: from `backend`, run `.\.venv\Scripts\python.exe -m pytest`. Frontend checks: from `frontend`, run `npm.cmd test`, `npm.cmd run typecheck`, and `npm.cmd run build`.

Never commit `.env`, secrets, uploaded contracts/playbooks, or generated credentials. Uploads are stored privately under `backend/storage/`.
