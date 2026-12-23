# Twiggy Genie Development Plan

## Current status

- Phase: 1 - Foundation (Phase 1 review passed; awaiting approval to start Phase 2)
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

- [ ] Registration and login
- [ ] JWT bearer authentication
- [ ] Argon2 password hashing
- [ ] User profiles
- [ ] Evaluation token endpoint
- [ ] Catalogue filtering and Haversine ETA
- [ ] Cart management
- [ ] Order lifecycle and tracking
- [ ] Confirmation security
- [ ] Persistent order simulator

## Phase 3 - MCP and guardrails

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
