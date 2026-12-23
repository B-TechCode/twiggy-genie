# Twiggy Genie

Twiggy Genie is an MCP-powered Agentic AI food ordering platform for India AI Open 2026.

## Phase 1 status

- FastAPI skeleton with `/` and `/api/health`
- Typed environment configuration
- SQLAlchemy database support with PostgreSQL override and SQLite fallback
- Normalized foundation models for users, profiles, restaurants, dishes, carts, orders, confirmations and conversations
- Alembic migration support
- Idempotent official-dataset seeder

## Phase 1 setup

From the repository root:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
alembic upgrade head
cd ..
backend\.venv\Scripts\python.exe scripts\seed_dataset.py
backend\.venv\Scripts\python.exe -m pytest -q backend/tests
```

Copy `.env.example` to `.env` before configuring a real PostgreSQL or Neon `DATABASE_URL`.

## Phase 1 verification

- 7 Phase 1 tests pass.
- `/` and `/api/health` were verified through a live local Uvicorn server.
- The official JSON dataset contains 120 restaurants, 3,000 dishes and 40 evaluation intents.
- Seeding is idempotent and preserves the original `R001`-`R120` and `D0001`-`D3000` IDs.
- Alembic upgrade and downgrade were verified against an isolated SQLite database.
- PostgreSQL connectivity is not yet claimed or verified because credentials are not configured.
