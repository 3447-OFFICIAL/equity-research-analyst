# AI Equity Research Analyst

Institutional-style AI equity research platform powered by FastAPI, Celery/Redis, PostgreSQL, Pinecone RAG, LangGraph multi-agent debate, ReportLab PDF export, and React 19 + Vite.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/release/python-3120/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green.svg)](https://fastapi.tiangolo.com)
[![React 19](https://img.shields.io/badge/React-19-blue.svg)](https://react.dev/)

## What Works Today

- **Authentication:** `POST /v1/auth/login` (bcrypt + JWT), `GET /v1/auth/me`, and single-use Redis WebSocket tickets (`POST /v1/auth/ws-ticket`) so bearer tokens are never placed in URLs or logs.
- **Cited 10-K Research Reports:**
  - `POST /reports/{ticker}?cik=...` queues a Celery job and persists a user-owned `reports` row.
  - `GET /reports` lists the authenticated user's reports (paginated).
  - `GET /reports/task/{task_id}` returns status, sanitized failure reason, or completed report (ownership-checked).
  - `GET /reports/task/{task_id}/pdf` downloads a real ReportLab PDF with verified quotes and disclaimer.
  - `WS /ws/reports/stream/{task_id}?ticket=...` streams live Redis Pub/Sub progress from the Celery worker.
- **Company & Filing Queries:** `GET /company/{ticker}` and `GET /filings/{ticker}` read ingested data from PostgreSQL.
- **Health Checks:** `GET /health` (liveness) and `GET /ready` (Postgres + Redis readiness).
- **React 19 UI:** Login, ticker + CIK validation, live WebSocket progress with polling fallback, report + verified citations viewer, PDF download, and recent report history.
- **Standalone Quant Modules:** DCF, Monte Carlo DCF, Altman Z / Piotroski F, portfolio Sharpe & correlation matrix, and XBRL CompanyFacts parser.

### Out of Scope / Optional Modules

Not wired into the main app: `ingestion/earnings/service.py` (placeholder), `ingestion/news/service.py` (`NotImplementedError`), `backend/valuation/financial_modeler.py` (mocked demo), `backend/reports/generator.py` (`NotImplementedError`), `llm_pipeline/` (QLoRA training scaffold), and `infrastructure/terraform/main.tf` (incomplete EKS/RDS skeleton missing `module.vpc`).

## Quick Start (Docker Compose)

1. Copy `.env.example` to `.env` and fill in `SECRET_KEY`, `OPENAI_API_KEY`, `PINECONE_API_KEY`, and optionally `ADMIN_EMAIL` / `ADMIN_PASSWORD`:
   ```bash
   cp .env.example .env
   ```
2. Start PostgreSQL, Redis, FastAPI, Celery worker, and React frontend:
   ```bash
   docker compose up --build -d
   ```
3. Run migrations and seed the initial admin account:
   ```bash
   docker compose exec backend alembic upgrade head
   docker compose exec backend python -m backend.database.seed
   ```
4. Open:
   - UI: `http://localhost:5173`
   - API docs: `http://localhost:8000/docs`

## Local Development (Python 3.12 + Node 22)

```bash
python3.12 -m venv .venv
source .venv/bin/activate  # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
ruff check .
pytest tests/ -v
```

Frontend:
```bash
cd frontend
npm install
npm run lint
npm run build
npm run dev
```

## License

MIT — see [LICENSE](LICENSE).
