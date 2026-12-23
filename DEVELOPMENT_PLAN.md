# Twiggy Genie Development Plan

## Current status

- Phase: 2 - Authentication and commerce API (implementation and final review complete; awaiting explicit approval for Phase 3)
- Existing: FastAPI skeleton with `/` and `/api/health`
- Python: 3.12.1
- Virtual environment: `backend/.venv`
- Database: SQLite local fallback configured; PostgreSQL override supported
- Official dataset: downloaded and extracted locally; retained untracked

## Phase 1 - Foundation

- [x] Inspect repository and preserve working code
- [x] Update `.gitignore` for secrets, environments, generated files and dataset assets
- [x] Create typed application configuration
- [x] Configure SQLAlchemy for PostgreSQL and local SQLite fallback
- [x] Create normalized SQLAlchemy models
- [x] Initialize Alembic
- [x] Create initial database migration
- [x] Download official dataset only with approval
- [x] Inspect dataset README and actual JSON/CSV fields
- [x] Create idempotent dataset seeding script
- [x] Add foundational database and configuration tests
- [x] Update development status and run Phase 1 tests

### Phase 1 review - 2026-12-23

- [x] Live `/` and `/api/health` endpoints verified
- [x] SQLAlchemy relationships and ownership foreign keys reviewed
- [x] PostgreSQL-sensitive model types identified and migration syntax reviewed
- [x] Isolated SQLite migration upgrade/downgrade/upgrade cycle passed
- [x] Exact dataset counts verified: 120 restaurants and 3,000 dishes
- [x] All 40 official intents verified locally
- [x] Idempotent seeding verified on an isolated database
- [x] Sensitive, database, virtual environment and cache paths confirmed ignored
- [x] Phase 1 pytest suite: 7 passed
- [ ] PostgreSQL connectivity/runtime compatibility: pending credentials and live validation

## Phase 2 - Authentication and commerce

- [x] Registration and login
- [x] JWT bearer authentication
- [x] Argon2 password hashing
- [x] User profiles
- [x] Evaluation token endpoint
- [x] Catalogue filtering and Haversine ETA
- [x] Cart management
- [x] Order lifecycle and tracking
- [x] Confirmation security
- [x] Timestamp-based persistent order status

### Phase 2 review - 2026-12-23

- [x] Authentication, profiles and evaluation isolation tests pass
- [x] Restaurant/menu filtering and Haversine ETA tests pass
- [x] Dietary, Jain, allergen and budget guardrail tests pass
- [x] Cart and confirmation security tests pass
- [x] Order placement, replay, cancellation and cross-user tests pass
- [x] Concurrent duplicate placement test confirms one order is created and one request is rejected
- [x] Session allergen and budget restrictions cannot be weakened by later cart requests
- [x] Isolated SQLite migration upgrade/downgrade/upgrade and populated Phase 1 data preservation verified
- [x] Alembic reports no migration drift; `pip check` reports no broken requirements
- [x] Full backend suite: 27 passed
- [ ] PostgreSQL runtime compatibility remains pending credentials
- [ ] LLM-level prompt-injection resistance is deferred to Phase 4; current API tests ensure catalogue description text is not treated as backend authorization and is not exposed by search responses
- [ ] Large-order additional approval token is a server-generated API gate, not a standalone proof of human consent; implement the human approval interaction in Phase 4
- [ ] Before MCP handlers are added, expose end-to-end catalogue and order workflows as service entry points; current reusable service functions cover cart state, checkout validation, fingerprints, ETA and confirmation invalidation, while route-level orchestration remains in FastAPI.

## Phase 2.9 - Shared commerce service layer refactoring

- [x] Extract service entry points for search, menu, cart, preview, placement, tracking and cancellation
- [x] Move filter, ownership, guardrail, ETA, confirmation, transaction and lifecycle logic out of REST handlers
- [x] Keep REST request validation/authentication and map transport-neutral `CommerceError` values to HTTP responses
- [x] Preserve cart update/removal/clearing and order history through shared services
- [x] Test direct service calls, REST/service parity, route delegation, cross-user checks, guardrails, replay, and cancellation
- [x] Add an internal high-value approval policy seam without changing the existing REST request contract
- [x] Full backend test suite: 31 passed
- [x] `pip check` clean; Alembic drift check found no new operations; Git diff check clean
- [ ] PostgreSQL runtime verification remains pending credentials
- [ ] Phase 3 remains unstarted and requires separate explicit approval

## Phase 3 - MCP and guardrails

- [ ] Wait for explicit project-owner approval before starting
- [ ] Official MCP SDK
- [ ] Streamable HTTP `/mcp`
- [ ] Eight mandatory tools
- [ ] Per-user bearer authentication
- [ ] Dietary and allergen guardrails
- [ ] Budget and confirmation guardrails
- [ ] Prompt-injection resistance tests

## Phase 4 - Agentic AI

- [ ] Gemini tool calling
- [ ] LangGraph orchestration
- [ ] MCP protocol integration
- [ ] Persistent conversation state
- [ ] Clarification logic
- [ ] Deterministic human approval state machine
- [ ] Streaming and tool traces

## Phase 5 - Frontend

- [ ] React and Vite setup
- [ ] Authentication and profile pages
- [ ] Genie chat dashboard
- [ ] Live cart and confirmation
- [ ] Order history and tracking
- [ ] Responsive and accessible UI

## Phase 6 - Evaluation and security

- [ ] Execute at least 25 official intents
- [ ] Record JSON and readable evaluation reports
- [ ] Security and guardrail tests
- [ ] MCP Inspector verification

## Phase 7 - Deployment and submission

- [ ] Docker configuration
- [ ] Neon and Render setup
- [ ] Vercel setup
- [ ] Public endpoint verification
- [ ] Documentation and security review
- [ ] Submission preparation
