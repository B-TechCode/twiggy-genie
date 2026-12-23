# AI Usage Log

## 2026-12-22

- **AI tool:** Copilot using the VS Code SDK
- **Task:** Inspect the repository and implement Phase 1 foundation
- **AI-generated suggestions/code:** Environment configuration, SQLAlchemy models, Alembic setup, dataset seed script, Phase 1 tests and documentation
- **Changes reviewed by the project owner:** Pending project-owner review
- **Tests executed:** Phase 1 pytest suite; Alembic downgrade/upgrade; idempotent dataset seeding
- **Test results:** 2 Phase 1 tests passed; database contained 120 restaurants and 3,000 dishes
- **Decisions and corrections:** Used SQLite as a local fallback with PostgreSQL override support; used Decimal/NUMERIC fields for money; retained official IDs; kept the official dataset untracked

## 2026-12-23

- **AI tool:** Copilot using the VS Code SDK
- **Task:** Comprehensive Phase 1 Foundation review and corrections
- **AI-generated suggestions/code:** Added endpoint, dataset, idempotent-seeding and constraint tests; made seeding transactional; added database constraints to models and migration; normalized requirements.txt encoding
- **Changes reviewed by the project owner:** Pending project-owner review
- **Tests executed:** 7 pytest tests; isolated Alembic upgrade/downgrade/upgrade; isolated `alembic check`; live Uvicorn root and health requests; `pip check`; requirements dry-run; JSON/database count checks; Git ignore and diff checks
- **Test results:** 7 passed; no broken installed requirements; no Alembic model/migration drift; live endpoints returned HTTP 200; dataset contained 120 restaurants, 3,000 dishes and 40 intents; development database contained 120 restaurants and 3,000 dishes
- **Decisions and corrections:** PostgreSQL runtime compatibility remains unverified; no cloud credentials or cloud resources were requested or created
