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

## 2026-12-23 - Phase 2

- **AI tool:** Copilot using the VS Code SDK
- **Task:** Implement Authentication and Commerce API foundation
- **AI-generated suggestions/code:** JWT and Argon2 auth; evaluation users; profiles; restaurant/menu APIs; Haversine ETA; reusable dietary/allergen/budget guardrails; cart management; secure confirmations; order placement and timestamp status tracking
- **Changes reviewed by the project owner:** Pending project-owner review
- **Tests executed:** Full pytest suite; targeted session-guardrail and concurrent-placement tests; isolated Alembic upgrade/downgrade/upgrade and seeded-data preservation; `alembic check`; `pip check`
- **Test results:** 27 tests passed; seeded restaurant/dish counts remained 120/3,000 after the Phase 2 migration; no Alembic drift; no broken installed requirements. PostgreSQL was not tested.
- **Decisions and corrections:** Added SQLite timezone normalization for confirmation and order timestamps; kept the original Phase 1 migration unchanged; moved order-status and order-snapshot changes into additive Phase 2 migrations; made stored cart allergen and budget restrictions cumulative; added reusable commerce service helpers; kept MCP and LangGraph dependencies untouched. The extra large-order approval ID is an API gate and does not itself prove a separate human approval.
- **Review limitations:** No live PostgreSQL credentials; no Phase 4 LLM prompt-injection testing; no Phase 3 MCP tools implemented or verified. Phase 3 remains gated on explicit user approval.

## 2026-12-23 - Phase 2.9 shared commerce services

- **AI tool:** Copilot using the VS Code SDK
- **Task:** Refactor REST commerce workflows into reusable shared service entry points before Phase 3
- **AI-generated suggestions/code:** Extracted catalogue search/menu, cart operations, order preview/placement/history/tracking/cancellation into ordinary Python functions; added transport-neutral commerce errors and an internal high-value approval policy interface; added direct-service tests.
- **Changes reviewed by the project owner:** Pending project-owner review
- **Tests executed:** Full pytest suite, `pip check`, Alembic drift check, `git diff --check`, Git status/stat, secret-pattern scan and ignored-file checks
- **Test results:** 31 passed with one Starlette/httpx deprecation warning; `pip check` found no broken requirements; Alembic drift check found no new operations; `git diff --check` was clean. No PostgreSQL runtime test was possible because credentials are unavailable.
- **Decisions and corrections:** REST routes keep HTTP validation and authentication; services accept a SQLAlchemy session and authenticated `User`, not a client-supplied user ID. REST maps `CommerceError` to HTTP. Future MCP/Genie integrations are not implemented. High-value approval remains a server-side policy seam; a persisted explicit user-consent workflow is Phase 4 work.

## 2026-12-23 - Phase 3 MCP and guardrails

- **AI tool:** Copilot using the VS Code SDK
- **Task:** Install and integrate the official MCP SDK, implement Streamable HTTP `/mcp`, and expose eight authenticated commerce tools
- **AI-generated suggestions/code:** Added FastMCP server integration, bearer-authenticated ASGI middleware, MCP session binding, eight typed MCP tools, protocol tests, and MCP documentation
- **Changes reviewed by the project owner:** Pending project-owner review
- **Tests executed:** Complete pytest suite; official MCP Python client protocol test; live Uvicorn `/mcp` initialization/discovery/workflow; `pip check`; Alembic drift; `git diff --check`; secret and ignore checks
- **Test results:** 36 passed with one Starlette/httpx deprecation warning; `pip check` clean; Alembic reported no drift. Live official client negotiated MCP protocol `2025-11-25`, discovered all eight tools, and completed an ordering workflow.
- **Decisions and corrections:** Added the MCP session-manager lifespan to FastAPI startup after a live 500 identified the missing lifespan. Middleware now validates bearer JWTs on every `/mcp` request and binds stateful MCP sessions to users. MCP tools call only shared commerce services and map domain errors to safe tool errors.
- **Limitations:** LLM-level prompt-injection resistance and separate persisted human approval remain Phase 4 work. PostgreSQL runtime verification remains blocked by missing credentials.

## 2026-12-23 - Phase 3 final cleanup

- **AI tool:** Copilot using the VS Code SDK
- **Task:** Normalize API/MCP timestamp serialization to explicit UTC and complete Phase 3 documentation and verification
- **AI-generated suggestions/code:** Added a shared UTC datetime serializer, applied it to preview and order responses, and added isolated regression checks for UTC offsets and REST cart clearing.
- **Manual evidence:** The project owner reports manually using MCP Inspector against `http://127.0.0.1:8000/mcp` with Streamable HTTP and JWT Bearer authentication, negotiating protocol `2025-11-25`. The owner reports successful discovery and execution of all eight tools, the complete search-to-order/cancel workflow, cart clearing, and rejection of confirmation replay. This is owner-reported manual evidence, not an automated test result independently reproduced during this cleanup.
- **Tests/commands:** `python -m pytest backend\tests -q` — 39 passed, 0 failed, 0 skipped; targeted regression selection — 4 passed; `python -m pip check` — no broken requirements; `python -m alembic check` — no new upgrade operations; `python -m compileall -q backend\app backend\tests` — passed; `git diff --check` — clean. Compared local JSON data to the development SQLite database: 120 restaurants, 3,000 dishes, 40 intents, exact restaurant/dish ID sets. The development database currently has 5 users and 1 order; this task did not modify or clear it.
- **Decisions and limitations:** Timestamp normalization occurs at the shared response boundary, preserving database compatibility and lifecycle calculations. PostgreSQL runtime verification, production deployment, Phase 4 prompt-injection resistance, and separate persisted human approval remain pending. A focused test also confirms unauthenticated POST to exactly `/mcp` is rejected without a redirect.
