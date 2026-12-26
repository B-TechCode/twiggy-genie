# Twiggy Genie Development Plan

## Current status

**26 December 2026 · Deployed, final submission checks pending.** Render production revision [`0e1850b`](https://github.com/B-TechCode/twiggy-genie/commit/0e1850b) deployed successfully at 4:29 PM IST after the participant replaced the JWT signing secret. Fresh authentication passed. Rejection of tokens signed with the old secret was not independently verified. See [SUBMISSION.md](SUBMISSION.md) for the current checklist.

| Phase | Delivered | Evidence |
|---|---|---|
| 1–2.9 | FastAPI, models, migrations, seeding, authentication and shared commerce services | Automated backend checks and historical local verification |
| 3 | Authenticated Streamable HTTP with eight MCP tools | Protocol tests and owner-reported public discovery |
| 4 | LangGraph agent, streamed chat, guardrails and approvals | Regression tests and earlier hosted ordering walkthrough |
| 5 | React frontend and order management | 8 frontend tests passed, deployed on Vercel |
| 6 | Evaluation runner and sanitized evidence | 15/25 passed, 0 failed, 10 unverified |
| 7 | Render, Neon, Vercel and internal ASGI routing | 145 backend tests passed, deployment succeeded, fresh authentication passed |

The dated phase records below describe evidence available at that time. Older pending items are historical. The final section tracks current submission work.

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
- [x] Phase 3 implementation started only after explicit approval and is now complete

## Phase 3 - MCP and guardrails

- [x] Official MCP SDK installed and inspected: `mcp==1.30.0`
- [x] FastMCP Streamable HTTP `/mcp` integration
- [x] MCP session-manager lifespan integrated with FastAPI
- [x] Eight mandatory tools
- [x] Per-user bearer authentication and JWT isolation
- [x] Dietary and allergen guardrails reuse shared services
- [x] Budget and confirmation guardrails reuse shared services
- [x] Protocol-level official MCP client discovery and ordering workflow
- [x] Dedicated MCP security, replay, cross-user and injection-output tests
- [x] Complete suite before final timestamp regressions: 36 passed; current suite: 39 passed
- [x] MCP Inspector manual interactive verification reported by the project owner
- [ ] LLM-level prompt-injection resistance remains for Phase 4
- [ ] PostgreSQL runtime compatibility remains pending credentials
- [x] UTC offsets are explicit in confirmation and order timestamps returned by REST and MCP
- [x] Automated regression coverage verifies timestamp serialization and REST cart clearing
- [ ] Production deployment and live PostgreSQL verification remain pending

### Phase 3 manual MCP Inspector evidence

The project owner reports manually testing the local server with MCP Inspector at
`http://127.0.0.1:8000/mcp`, using Streamable HTTP, a JWT Bearer header, and negotiated
protocol version `2025-11-25`. All eight mandatory tools were discovered and executed.
The reported workflow searched restaurants (18 matches, five on the first page), retrieved
18 dishes for R001, added D0001 (Mysore Masala Dosa, ₹343), viewed cart ID 5/version 2,
previewed and placed Order ID 1, tracked and cancelled it, then verified an empty cart with
version 3. Replaying the confirmation was rejected with `CONFIRMATION_REPLAYED`.

This is project-owner-reported manual evidence, distinct from automated pytest/protocol tests.
No token or confirmation secret is recorded. Inspector reproduction: start the local FastAPI
server, issue an evaluation JWT from `POST /api/eval/token`, launch `npx
@modelcontextprotocol/inspector`, select Streamable HTTP, set the exact endpoint above, add
`Authorization: Bearer <evaluation-token>`, initialize, and execute the eight tools in the
documented workflow. Do not copy tokens or confirmation IDs into logs or documentation.

## Phase 4 - Agentic AI

- [x] LangGraph 1.3.6 and Gemini integration 4.6.1 compatibility resolved and pinned
- [x] Configurable exact `/mcp` endpoint and agent limits
- [x] Authenticated, user-isolated MCP client for all eight tools
- [x] Persistent `conversations`, `chat_messages`, and `order_approvals` models
- [x] Additive migration `fd10b3697a33`
- [x] LangGraph intent/tool graph with bounded iterations and tool calls
- [x] Deterministic human-approval state machine
- [x] Separate high-value second approval
- [x] Existing REST cart update/remove adapter for quantity changes and swaps
- [x] Authenticated chat and approval endpoints
- [x] SSE event contracts and safe tool-result sanitization
- [x] Mocked LLM, ownership, injection, approval and replay tests
- [x] Bounded transient Gemini retries with jitter, `Retry-After`, and request deadlines
- [x] Provider retry settings configurable; SDK-level retries disabled to prevent multiplication
- [x] Sanitized SSE provider error codes preserve correlation IDs
- [x] Gemini-compatible tool schema conversion retains server-side input validation
- [x] Peanut and tree-nut restriction parsing are distinct
- [x] MCP session teardown order reviewed and tested
- [x] Conversation timestamps serialized as timezone-aware UTC
- [ ] Live Gemini API smoke test; requires an owner-provided key and explicit approval
- [ ] Live external deployment and PostgreSQL runtime verification
- [ ] Phase 5 frontend implementation

### Phase 4.1 verification scope

Automated mocked-provider tests cover HTTP 503 retry/success and exhaustion, HTTP 429 with
`Retry-After`, permanent errors without retries, attempt and overall deadlines, continuation after a
transient model failure without repeating a completed MCP operation, sanitized SSE errors, allergen
interpretation, session cleanup order, and explicit UTC conversation timestamps. These tests do not
make Gemini requests. The complete backend suite reports 61 passed, 0 failed, and 0 skipped;
`pip check`, Python compilation, Alembic drift check, and `git diff --check` passed. Live Gemini
inference and production deployment are still pending owner approval and configuration.

The MCP SDK's documented client context nesting is HTTP client, Streamable HTTP transport, then
`ClientSession`; teardown therefore occurs session, transport, then HTTP client. The client enables
transport session termination during close. The reported `anyio.ClosedResourceError` was not
reproduced in the local automated tests; installed SDK shutdown behavior was inspected, and no
third-party exception was silenced.

### Phase 4.2 corrective verification

- [x] Route clear approval/rejection phrases only to the persisted owner-bound approval state machine; the model cannot place orders
- [x] Require a separate second user message for high-value approvals and preserve replay/stale-preview checks
- [x] Resolve supported latest-order tracking/cancellation requests from the authenticated user's orders
- [x] Format checkout previews deterministically with item/restaurant names, price breakdown, address, ETA and supported-city IST time
- [x] Filter unsupported allergy-safety wording and state that catalogue allergen data cannot guarantee cross-contact safety
- [x] Preserve actionable structured budget errors and stop proposed cart mutations after a terminal failure
- [x] Pair trace events for actually started tool operations; do not report calls that were never started
- [x] Remove URLs and approval credentials from assistant text
- [x] Canonicalize decimal values in approval fingerprints to avoid false invalidation from SQLite/NUMERIC scale formatting
- [x] Complete backend suite: 90 passed, 0 failed, 0 skipped; focused regressions: 6 passed
- [x] Pylance syntax checks passed for changed runtime, approval, presentation, and test modules
- [x] `pip check` clean; Alembic reports no new operations; compile and `git diff --check` pass
- [x] Final worktree review found no credential-shaped literals or tracked environment/database/dataset artifacts
- [ ] Live Gemini, external MCP lifecycle, PostgreSQL and deployment verification remain pending; no live inference was run for this correction
- [ ] Phase 5 frontend implementation

### Phase 4.3 lifecycle correction

- [x] Reproduced a local MCP shutdown `RuntimeError`: `AsyncExitStack.aclose()` ran in a new task, different from the task that entered the MCP SDK/AnyIO task group
- [x] Close MCP resources in the owning task, with a bounded timeout and explicit sanitized failure logging; no SDK source changed
- [x] Log MCP initialization/DELETE status/cleanup duration and SSE completion/cancellation duration using correlation IDs
- [x] Enforce a single terminal `done` across runtime and FastAPI SSE error handling
- [x] Real local Streamable HTTP + mocked Gemini + FastAPI SSE test consumes response within a timeout, verifies one `done`, one assistant/tool record, one catalogue call and MCP DELETE
- [x] Real session cleanup tested after provider error, model timeout and client disconnect; interrupted cart mutation is not replayed
- [x] Cleanup timeout is bounded, cancels in the owning task and is surfaced with a sanitized `MCP_CLEANUP_TIMEOUT`
- [x] Allergen response sanitizer leaves one concise, accurate catalogue/cross-contact disclaimer
- [x] Complete backend suite: 97 passed, 0 failed, 0 skipped
- [x] `pip check`, Python compilation, Alembic drift and `git diff --check` pass; no database migration or reset was performed
- [ ] The exact supplied live PowerShell timeout cause remains unconfirmed: the supplied assistant-persistence timestamp is after MCP context exit in this code, so it does not demonstrate that cleanup was blocked in that request
- [ ] Owner should repeat the live PowerShell request to validate deployment-specific response closure; no live Gemini request was run here
- [x] Phase 5 frontend implementation completed; details and verification recorded below

## Phase 5 - Frontend

- [x] Vite/React/TypeScript scaffold, Tailwind CSS, React Router, Lucide icons, and native Fetch
- [x] Environment-based API URL with local default; no frontend secrets
- [x] Registration, login, tab-scoped session, protected routes, bearer requests, and 401 handling
- [x] Profile and preferences for name, address, city, paired coordinates, diet, allergens and budget
- [x] Responsive conversation sidebar, conversation history, chat composer and suggested prompts
- [x] Authenticated POST SSE parser for fragmented UTF-8, CRLF, multiple events and multiline data
- [x] Safe tool execution traces with status, duration and summaries
- [x] Backend-authoritative cart, quantity changes, removal, totals, budget and declared allergen notes
- [x] Structured approval/rejection, expiry/staleness handling, and second action for high-value approvals
- [x] Order history, details, status timeline, 30-second tracking refresh and permitted cancellation
- [x] Mocked frontend tests for SSE parsing, money formatting, 401 handling, traces, cart state and approval lock/expiry
- [x] Repeated identical successful cart additions are suppressed per request; prior successful cart changes remain accurately reported after later failures
- [x] Persisted tool results use compact collapsible summaries; assistant Markdown supports bold, lists and line breaks without raw HTML
- [x] Mobile Cart control no longer overlaps the composer; cancelled orders hide delivery estimates and use the accurate "Order total" label
- [x] Focused Markdown, persisted-tool-summary, and cancelled-order presentation regressions added
- [x] Correction verification: backend suite 99 passed; frontend suite 8 passed; `npm run lint` clean; `npm run build` TypeScript check and Vite build passed
- [ ] Browser-driven UI verification and live backend integration
- [ ] Production token-storage/security review and deployment configuration

## Phase 6 - Evaluation and security

- [x] Reusable authenticated evaluation runner selects 25 official intents by default and supports all 40
- [x] Deterministic checks use structured tool results, cart/order state and approval state
- [x] Multi-turn follow-ups and opt-in structured approval support
- [x] JSON and Markdown reports include sanitized scenario failures and measured metrics when available
- [x] Existing backend security tests reused for diet/Jain/allergen/budget, injection, cross-user isolation, expiry, replay and high-value approval
- [x] Deterministic runner tests use mocked HTTP; no Gemini requests
- [x] Plan-only preflight report records 25 selected, 0 executed, 25 skipped and no measured metrics
- [x] Preserve the 25-scenario live baseline and verify Phase 6.1 corrections offline
- [x] Preserve Phase 6.1 live results (15/25 passes, 3 application failures, 7 skipped)
- [x] Reproduce and correct scenarios 3, 12 and 19 at the authenticated SSE endpoint
- [x] Add targeted selection, coverage, overall pass rate and independent constraint counts
- [x] Verify 27 focused tests and 125 backend tests against temporary SQLite
- [x] Run the nine targeted scenarios using the Phase 6.2 README command
- [x] Run the full 25-scenario evaluation separately and review unverified checks
- [ ] Repeat MCP Inspector verification for Phase 6
- [ ] Token usage/cost measurement; current API does not expose provider usage

The official scenario 5 profile budget is ₹400 while its expectation asks for a second approval
above ₹2,000. The evaluator does not rewrite official inputs; this scenario may not reach the
expected approval state. Evaluation users and orders persist, so run against a dedicated isolated
SQLite database. PostgreSQL runtime compatibility remains unverified.

### Phase 6.3 completion, 25 December 2026

- [x] Verify [final results](evals/reports/final/phase6-2.md) and prepare sanitized copies.
- [x] Record 25 attempts, 15 passes, zero failures and ten unverified scenarios. Overall pass rate and coverage were 60% each. Verified success was 100% among 15 outcomes.
- [x] Record three safe refusals, zero detected violations in 21 assessed scenarios and seven unverified constraint checks.
- [x] Record mean tool calls of 3.84, mean latency of 13,906.4 ms, p95 latency of 48,875 ms and zero terminal provider or application failures.
- [x] Retain prior regression evidence of 125 backend and 8 frontend tests passed.

Remaining limitations include insufficient recommendation and order evidence, the scenario 5
budget conflict and unavailable Spice House 7 in scenario 6. Operator-reported Gemini 503,
504 and timeout errors recovered through retries. The MCP SDK standalone SSE writer produced
a cleanup `ClosedResourceError`. Token usage and cost remain unavailable. Production PostgreSQL
compatibility remains unverified. No deployment work was undertaken in this review.

## Phase 7 - Deployment and submission

- [x] Configure Render Free, Neon PostgreSQL and Vercel Hobby.
- [x] Correct public MCP host validation and support internal SDK requests via HTTPX ASGI.
- [x] Verify the earlier deployment manually for discovery, authenticated search, cart, budget rejection, explicit checkout, placement, tracking, cancellation and replay rejection without a duplicate order.
- [x] Rotate the JWT signing secret and redeploy successfully, as reported by the owner.
- [x] Review documentation, tracked files and locally available Git history for credential patterns.
- [x] Prepare [submission notes](SUBMISSION.md) and link the [sanitized evaluation](evals/reports/final/phase6-2.md).
- [x] Confirm `GET /api/health` returned `healthy` and fresh authentication passed after rotation.
- [x] Verify evaluator access through fresh `POST /api/eval/token` issuance. Each evaluation identity has its own cart. Web evaluators can also self-register.
- [x] Verify public MCP `initialize` (HTTP 200), `notifications/initialized` (HTTP 202) and discovery of all eight mandatory tools.
- [x] Create and test the dedicated Twiggy Demo account.
- [x] Test production restaurant search, cart addition, budget enforcement, order preview, explicit confirmation, tracking and cancellation.
- [ ] Confirm whether test-login documentation is required. If so, provide instructions and Twiggy Demo access through the private submission channel.
- [ ] Repeat the end-to-end flow in an incognito window.
- [ ] Check repository access, required portal fields, attachments and demo requirements against the official brief. Review and publish the documentation, then submit manually.

Docker packaging was proposed earlier. The reported deployment uses native Python and Vercel. No Docker completion claim is made.
