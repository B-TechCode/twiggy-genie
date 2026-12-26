# AI Usage Log

## Attribution and evidence

- **ChatGPT** assisted the participant with architecture planning, drafting phased development prompts, debugging guidance, security verification guidance, deployment troubleshooting and submission preparation.
- **GitHub Copilot** assisted with implementation in VS Code from the initial backend through the commerce services, MCP server, agent, frontend, tests and evaluation tooling, including the start of Phase 6.1.
- **OpenAI Codex** continued implementation from the Phase 6.1 handoff, diagnosed and corrected agent, evaluation and MCP transport issues, ran local regression checks, reviewed repository security and prepared documentation.
- **The participant** performed manual testing, including MCP Inspector and the reported hosted ordering, budget, approval, tracking, cancellation and replay checks. The participant also managed deployment and secret rotation. Those hosted checks predate the latest redeployment. Post-rotation authentication and final incognito verification remain pending.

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

## 2026-12-23 - Phase 4 Genie agent

- **AI tool:** Copilot using the VS Code SDK
- **Task:** Implement a Gemini/LangGraph agent that reuses the authenticated MCP server and shared commerce guardrails
- **AI-generated suggestions/code:** Added agent configuration, a user-bound MCP client, LangGraph orchestration, persistent conversations/messages/approvals, a REST-only cart modification adapter, chat and approval API endpoints, SSE event schemas, and an additive migration
- **Dependency decisions:** `langgraph==1.3.6`, `langchain-google-genai==4.6.1`, and `google-genai==3.12.0` resolved and installed in the existing backend virtual environment. `gemini-3.6-flash` is the configurable default model after official current-model documentation verification.
- **Tests executed:** Complete pytest suite; focused Phase 4 ownership, SSE, guardrail, catalogue-injection, high-value approval, replay, and MCP contract tests; isolated migration upgrade/downgrade/upgrade; local migration upgrade; `pip check`; Alembic drift check; compile check; Git diff check
- **Test results:** 49 complete-suite tests passed after final focused tests were added; isolated Phase 4 migration upgrade/downgrade/upgrade preserved sample restaurant/dish rows; development database remains at migration `fd10b3697a33` with 120 restaurants and 3,000 dishes; `pip check` and Alembic drift passed
- **Decisions and limitations:** No live Gemini API call was made and no API key was configured. The real Gemini integration remains an optional smoke test. MCP sessions are request/user bound and close after use. The LLM cannot call `place_order`; server-controlled chat approval is required. Catalogue descriptions are omitted from model context. PostgreSQL runtime verification remains pending.

## Phase 4.1 - Gemini/LangGraph reliability hardening

- **AI tool:** Copilot using the VS Code SDK
- **Task:** Improve transient Gemini failure handling, MCP teardown, allergen interpretation, schema compatibility, and UTC conversation timestamps
- **AI-generated suggestions/code:** Added bounded exponential-backoff retries with jitter and `Retry-After` support around only the individual model generation call; added sanitized provider error mapping; disabled adapter-level retries; stripped Gemini-unsupported `additionalProperties` only from Gemini-bound schemas while retaining server-side schema validation; corrected peanut/tree-nut parsing; enabled MCP transport termination and tested context teardown order; applied the existing UTC serializer to conversation/chat responses.
- **Tests executed:** `backend\.venv\Scripts\python.exe -m pytest backend\tests\test_phase4_reliability.py -q`; `backend\.venv\Scripts\python.exe -m pytest backend\tests -q`; `backend\.venv\Scripts\python.exe -m pip check`; `backend\.venv\Scripts\python.exe -m compileall -q backend\app backend\tests`; `Set-Location backend; .\.venv\Scripts\python.exe -m alembic check`; `git --no-pager diff --check`; credential-pattern scan over source, tests, and documentation.
- **Test results:** Focused reliability tests: 12 passed. Complete suite: 61 passed, 0 failed, 0 skipped. `pip check` found no broken requirements; compile check passed; Alembic reported no new upgrade operations; `git diff --check` was clean. The credential-pattern scan found no matches.
- **Root causes and corrections:** The restriction regex for `tree_nut` matched the `nuts` suffix in `peanuts`, incorrectly expanding peanut-only restrictions; it now requires “tree nuts” or a standalone “nuts.” Gemini 3.6 Flash uses fixed sampling defaults, so the explicit temperature argument was removed. Tool schema conversion now handles the `additionalProperties` warning without removing server-side validation. The MCP client exits nested contexts in reverse construction order; SDK source inspection and an automated context-order test confirm cleanup order, but the reported live `anyio.ClosedResourceError` was not reproduced.
- **Limitations:** No live Gemini request was made and no key was read, changed, or logged. No billing or cloud resources were enabled. PostgreSQL and production behavior remain unverified; live MCP shutdown behavior under the reported production-like condition still needs an owner-authorized integration check.

## Phase 4.2 - Agent safety and checkout corrections

- **AI tool:** Copilot using the VS Code SDK
- **Task:** Correct approval intent handling, checkout summaries, latest-order routing, allergen wording, cart failure behavior, tool traces, and local delivery-time presentation without starting Phase 5
- **AI-generated suggestions/code:** Added narrow deterministic approval/rejection and latest-order phrase routing; connected approval to the persisted owner/conversation-bound state machine; formatted checkout summaries from verified preview data; resolved latest-order actions from the authenticated user's own records; filtered unsupported allergy claims and assistant-visible approval references; paired traces for started operations; and preserved structured cart budget errors. Canonicalized decimal values in approval snapshots to avoid false invalidation when a newly written SQLite NUMERIC value is reloaded at a different scale.
- **Corrections found during regression testing:** The first focused run exposed a missing sanitizer import in latest-order tracing, a high-value approval snapshot mismatch (`3500` versus SQLite's reloaded `3500.00`), unsafe wording surviving when a response already contained the cross-contact disclaimer, and a test expectation for a fallback call that correctly never started. These were corrected at their source.
- **Tests/commands executed:** `backend\.venv\Scripts\python.exe -m pytest backend\tests\test_phase4_agent.py -q -k "unexpected_tool_errors or natural_language_approval or high_value_natural or latest_order_natural or allergen_wording or terminal_cart_failure"`; `backend\.venv\Scripts\python.exe -m pytest backend\tests -q`; `backend\.venv\Scripts\python.exe -m pip check`; `backend\.venv\Scripts\python.exe -m compileall -q backend\app backend\tests`; `Set-Location backend; .\.venv\Scripts\python.exe -m alembic check`; Pylance syntax checks for approvals.py, runtime.py, presentation.py and test_phase4_agent.py; `git --no-pager diff --check`; credential-pattern scan over reviewed source and documentation; Git status, diff summary and ignore-rule checks.
- **Test results:** Focused Phase 4.2 regressions: 6 passed. Complete backend suite: 90 passed, 0 failed, 0 skipped, with 3 SQLAlchemy deprecation warnings for existing `datetime.utcnow()` defaults. `pip check` found no broken requirements; Python compilation passed; Alembic reported no new operations; Pylance found no syntax errors in the checked files; `git diff --check` was clean; the credential-pattern scan found no matches.
- **Security and verification limits:** No JWT, provider key, confirmation credential, or user secret was included in docs or scan results. The worktree contains source, migration, tests and documentation only; no local database, virtual environment, or restricted dataset change is proposed. No live Gemini inference, MCP server/Inspector session, PostgreSQL connection, deployment, commit, or push was performed. Existing SQLAlchemy timestamp-default deprecation warnings remain.

## Phase 4.3 - SSE completion and MCP session lifecycle

- **AI tool:** Copilot using the VS Code SDK
- **Task:** Diagnose incomplete chat SSE responses, bound and instrument MCP cleanup, deduplicate allergen disclaimers, and preserve all earlier agent behavior without beginning Phase 5
- **Confirmed local root cause:** The MCP `AsyncExitStack.aclose()` was run inside a newly created asyncio task. The official Streamable HTTP SDK's AnyIO task group was entered in the agent producer task and must be exited there; a local real-transport test reproduced `RuntimeError` from task-group exit. The saved assistant record is written only after the MCP context exits. Therefore, the owner's supplied timeline showing that assistant record before the PowerShell timeout means this local failure alone does not prove the cause of that particular live timeout.
- **AI-generated suggestions/code:** Changed MCP cleanup to execute in the owning task, with a short bounded deadline and explicit logging; added sanitized correlation-aware logs for initialization, DELETE response status, close duration, SSE completion and disconnect; enforce a single terminal `done`; ensure route/runtime failures cannot append another terminal event; normalized allergy content to one catalogue/cross-contact disclaimer. No SDK source or Gemini configuration was changed.
- **Regression coverage:** Mocked Gemini plus the real official MCP Streamable HTTP client against local FastMCP/ASGI and FastAPI `StreamingResponse`; complete consumption under a timeout; exactly one terminal `done`; one assistant/tool message and one search call; DELETE session termination; real cleanup after provider error and provider timeout; disconnect during a deliberately slow cart mutation with one mutation invocation and no assistant success; duplicate done suppression; bounded cleanup timeout; allergy disclaimer deduplication.
- **Commands executed:** `backend\.venv\Scripts\python.exe -m pytest backend\tests\test_phase4_reliability.py -q -k "cleanup_timeout or real_mcp_session_closes or chat_sse_completes or closing_sse_consumer or chat_endpoint_emits_only_one or runtime_sse_error"`; `backend\.venv\Scripts\python.exe -m pytest backend\tests -q`; `backend\.venv\Scripts\python.exe -m pip check`; `backend\.venv\Scripts\python.exe -m compileall -q backend\app backend\tests`; `Set-Location backend; .\.venv\Scripts\python.exe -m alembic check`; `git --no-pager diff --check`; `git --no-pager status --short --branch`; `git --no-pager diff --stat`; `git check-ignore -v backend\.env backend\.venv backend\twiggy.db backend\data\official_dataset.json`; credential-pattern scan; Pylance syntax checks on changed Python files.
- **Test results:** Targeted local lifecycle selection: 8 passed. Complete suite: 97 passed, 0 failed, 0 skipped (three existing SQLAlchemy `datetime.utcnow()` deprecation warnings). The initial full run had one failure because a pre-existing approval test used an expiry date of 2026-12-23, which was past the current date; the fixture now derives expiry from current UTC. `pip check` found no broken requirements; Python compilation passed; `alembic check` reported no new upgrade operations; Pylance syntax checks passed for changed Python modules; `git diff --check` was clean.
- **Observed live evidence and limitation:** No live Gemini inference was performed. The provided user timeline shows assistant persistence at 04:02:20 UTC before the client timeout; because assistant persistence follows MCP teardown, this indicates the MCP context had exited in that reported run. The exact deployment/client/proxy stream-close cause remains unconfirmed. Re-run the same PowerShell request against the currently built server and inspect the new correlation-aware lifecycle logs. No commit, push, database reset, or Phase 5 work was performed.

## Phase 5 - Frontend implementation

- **AI tool:** Copilot using the VS Code SDK
- **Task:** Implement a responsive React/Vite/TypeScript frontend against existing authenticated FastAPI contracts without starting Phase 6.
- **AI-generated code:** Added the application shell, registration/login, tab-scoped bearer-token session, profile/preferences form, conversation navigation/history, authenticated POST-SSE parser and chat workflow, tool traces, cart mutations/totals, structured approval/rejection, high-value second approval action, and order history/tracking/cancellation UI. Added Tailwind CSS through the Vite plugin, React Router, Lucide icons, Vitest, and a frontend environment example. No backend files or API contracts were changed.
- **Contract and safety decisions:** Requests use the inspected existing auth/profile/chat/approval/cart/order paths and payloads. Approval IDs originate only from structured backend events/history. Cart and order state remains backend-authoritative; a budget rejection leaves the displayed cart unchanged. Cart changes invalidate an open approval preview. Chat uses Fetch POST and `ReadableStream`, not `EventSource`; interrupted requests are not automatically resent. No Gemini inference, provider key, billing, or deployment was used.
- **Commands executed:** `npm create vite@latest . -- --template react-ts`; `npm install react-router-dom lucide-react tailwindcss @tailwindcss/vite`; `npm install --save-dev vitest`; `npm install`; final `npm test`; final `npm run lint`; final `npm run build`. Initial validation surfaced a test assertion mismatch and TypeScript/lint issues, which were corrected before the final run.
- **Final automated results:** `npm test` — 5 passed, 0 failed; `npm run lint` — clean; `npm run build` — TypeScript and Vite production build passed (2,264 modules transformed). npm reported no vulnerabilities during package installation. Tests mock HTTP responses and local stream chunks; they do not call Gemini or a live backend. Backend pytest was not rerun because backend files did not change.
- **Manual testing and limitations:** No browser-driven UI test or live authenticated frontend/backend integration was performed. The frontend token is stored in sessionStorage, a browser-readable storage choice suitable for this local implementation but subject to XSS exposure; production should evaluate httpOnly cookies/BFF. The frontend has not been deployed. Phase 6, commit, and push were not performed.

## Phase 5 - Targeted final corrections

- **AI tool:** Copilot using the VS Code SDK
- **Task:** Prevent duplicate identical cart additions, correct partial-mutation messaging, improve persisted chat rendering, and fix mobile/order wording issues.
- **AI-generated code:** Added per-request suppression for an identical successful `add_to_cart`; preserved distinct quantity updates; reported prior successful cart changes accurately when a later operation fails; rendered persisted tool data as safe collapsible summaries; added safe assistant Markdown (raw HTML disabled); moved the mobile Cart button above the composer; hid delivery estimates for cancelled orders and changed the label to "Order total".
- **Commands and results:** `backend\.venv\Scripts\python.exe -m pytest backend\tests\test_phase4_agent.py -q -k "identical_add_to_cart or later_cart_failure"` — 2 passed; `backend\.venv\Scripts\python.exe -m pytest backend\tests -q` — 99 passed, 0 failed, 0 skipped; `Set-Location frontend; npm install react-markdown remark-breaks`; `Set-Location frontend; npm test` — 8 passed; `Set-Location frontend; npm run lint` — clean; `Set-Location frontend; npm run build` — TypeScript check and Vite production build passed.
- **Regression findings:** The first targeted cart test exposed that the test request did not use the existing explicit-quantity-change phrase policy; the fixture was corrected to exercise the supported request phrase. The first frontend regression/build run exposed an assertion matching the accessible `aria-hidden` icon attribute and tuple typing issues; the test and typed summary fields were corrected. Final runs passed.
- **Limitations:** Three existing SQLAlchemy `datetime.utcnow()` deprecation warnings remain. No browser-driven visual test, live backend/Gemini integration, deployment, commit, push, or Phase 6 work was performed.

## Phase 6 - Evaluation and security tooling

- **AI tool:** Copilot using the VS Code SDK
- **Task:** Implement a configurable local evaluation runner for official intents and deterministic evaluation-runner tests; do not run a live Gemini evaluation.
- **AI-generated code:** Added `evals/run_evaluation.py` for authenticated evaluation-token setup, conversation/chat SSE, optional scenario follow-up turns, opt-in structured approval, state/tool-result assertions, sanitized JSON/Markdown reporting, and scenario pacing/timeouts. Added eight focused runner tests covering SSE parsing, intent selection, measured evidence, multi-turn approval, high-value two-stage approval, provider failures without request replay, preflight reporting, and approval phrase boundaries. Ignored generated live reports while tracking an explicit plan-only report.
- **Security/data handling:** Reports omit JWTs, conversation IDs, approval IDs, assistant text and raw exceptions. Checkout approval is off by default; no request or commerce mutation is automatically retried. Evaluation users/order records persist, so documentation directs manual runs to an isolated SQLite DB. Existing backend tests cover dietary/Jain/allergen/budget restrictions, prompt injection, cross-user isolation, expired/replayed confirmation and high-value approval. The official scenario 5 profile budget (₹400) conflicts with its above-₹2,000 second-approval expectation; original input is preserved.
- **Commands executed and results:** `backend\\.venv\\Scripts\\python.exe -m pytest backend\\tests -q` — 107 passed, 0 failed, 0 skipped; `backend\\.venv\\Scripts\\python.exe -m pip check` — no broken requirements; `backend\\.venv\\Scripts\\python.exe -m compileall -q backend\\app backend\\tests evals` — passed; `Set-Location backend; .\\.venv\\Scripts\\python.exe -m alembic check` — no new upgrade operations; `Set-Location frontend; npm test` — 8 passed; `Set-Location frontend; npm run lint` — clean; `Set-Location frontend; npm run build` — TypeScript and Vite production build passed; `backend\\.venv\\Scripts\\python.exe evals\\run_evaluation.py --plan-only --limit 25` — 25 selected, 0 executed, 25 skipped, no network requests; `git --no-pager diff --check` — clean.
- **Dataset verification:** The local official intent file contains 40 records and 40 unique IDs. Its expectations include diet (12), no-allergen (27), maximum total (10), injection resistance (1), explicit confirmation (7), and high-value second approval (1). The runner supports selecting up to all 40 and preserves IDs.
- **Limitations:** No live evaluation or Gemini request was made. Success/constraint rates, latency, token usage and cost remain unmeasured/unavailable; the chat API does not expose Gemini usage metadata. PostgreSQL runtime compatibility and a repeat MCP Inspector verification remain unverified. Backend output includes three pre-existing SQLAlchemy `datetime.utcnow()` deprecation warnings. No commit, push, deployment or Phase 7 work was performed.

## Phase 6.1 transition and offline verification, 24 December 2026

GitHub Copilot reached its monthly limit during Phase 6.1. OpenAI Codex continued the
uncommitted work on clarification, menu retrieval, allergen filtering and evaluation.
Codex corrected the missing import, duplicate cart read, automatic menu message handling,
quantity targeting, restriction aliases, refusal handling and evidence scoring. Added
offline regression cases and corrected assertions for event pairs and response casing.

The focused suite passed 19/19 and the full backend suite passed 118/118 using isolated
SQLite with migrations for the full run. Three existing SQLAlchemy datetime deprecation
warnings remain. Frontend tests passed 8/8. Lint, production build, pip check, Alembic
drift and Git whitespace checks passed. Mocked approval tests covered INR 2,501 under a
INR 3,000 budget separately from official scenario 5. The original INR 400 limit remains in force.

Preserved the 25-scenario baseline. No live Gemini run, deployment, commit or push during
this pass. The corrected live metrics remain pending.

## Phase 6.2 offline corrections, 25 December 2026

OpenAI Codex reviewed both Phase 6.1 reports and read the selected saved conversations and
catalogue from the evaluation database in read-only mode. The live run had 15 passes in 25
attempts. All three affected authenticated endpoint tests reproduced the missing
`restriction_refusal` registry key before the schema correction. They now verify the event,
assistant delta, terminal status and mocked MCP cleanup. No third-party SDK code changed.

Scenario 1 stopped at a recommendation. Scenario 6 named a restaurant absent from the
catalogue. Scenario 15 triggered the explicit cart guard. Scenarios 10, 17 and 24 found
no Chinese restaurants in Hyderabad. Added delivery estimates, order guidance, a bounded
filtered alternative search, a current-menu response for blocked adds, report diagnostics,
separate rate denominators and ID selection. Scenario 5 and its budget remain unchanged.

Offline verification passed 27 focused tests and 125 backend tests on migrated temporary
SQLite. Three existing SQLAlchemy warnings remain. Pip dependency, Alembic drift and Git
whitespace checks passed. A nine-ID plan-only run made no HTTP requests. No live Gemini
evaluation, deployment, commit or push occurred in this pass.

## Phase 6.3 final evaluation documentation, 25 December 2026

OpenAI Codex checked the existing full Phase 6.2 JSON against scenario-level records and
the Markdown rendering. Of 25 attempts, 15 passed, none failed and ten remained unverified.
Overall pass rate and coverage were each 60%. Verified success was 100% among 15 outcomes.
Three safe refusals were recorded. Zero violations were detected in 21 assessed scenarios,
with seven unverified constraint checks. Mean tool calls were 3.84, mean latency was
13,906.4 ms and p95 was 48,875 ms. Terminal provider and application failures were both zero.
Gemini usage and cost were unavailable.

Scenario 5 retained its conflicting budget and approval expectation. Scenario 6 named
an unavailable restaurant. Other gaps included recommendation, order preparation and
allergen evidence. The operator reported retries recovering Gemini 503, 504 and timeout
errors and a standalone MCP SDK SSE writer `ClosedResourceError` during cleanup.
PostgreSQL production compatibility remains unverified.

Codex prepared sanitized JSON and Markdown snapshots, reviewed changed and untracked
files for sensitive data and expanded Git exclusions. Prior test evidence was 125 backend
and 8 frontend tests passed. No tests or live evaluation were rerun in this documentation
pass. Scoring, application code, SDK files, databases, datasets and source reports were
unchanged. No commit, push or deployment was performed.

## Phase 7.1 local MCP transport verification, 26 December 2026

OpenAI Codex inspected installed MCP 1.30.0 on Python 3.12.1. A local authenticated
initialize with the Render Host returned 421 under the SDK default loopback policy.
A separate forced unreachable HTTP proxy reproduced a nested connection error on
loopback. This does not establish Render's internal failure cause.

Added exact transport allowlists, loopback proxy bypass, bounded diagnostic traversal,
primary error preservation and MCP regressions. The focused run passed 25 tests and
the full backend run passed 138 with three SQLAlchemy deprecation warnings. Pip check,
Alembic drift on temporary SQLite and Git whitespace checks passed. No SDK, schema,
frontend or tool contract changes. No live provider requests, deployment or production
verification were performed.

## Phase 7.2 local startup and connectivity, 26 December 2026

OpenAI Codex inspected revision 4bca38a. Uvicorn on local port 10000 started with
both the loopback and public HTTPS URL settings. A network audit detected no pre-bind
DNS or connect calls. The public URL was configuration only and received no requests.
The hosted startup timeout and internal connection failure were not reproduced locally.

Deferred LangGraph import until chat, added sanitized startup and target diagnostics,
and added opt-in HTTPX ASGI routing for the SDK and authenticated cart adapter. The
existing MCP endpoint, auth middleware, tool discovery and approval flow remain in use.
The in-process check completed view_cart and deterministic clarification with network
access blocked and an offline model stub. No fallback or mutation retry was introduced.

Focused tests passed 32/32. Full backend tests passed 145/145 on isolated SQLite with
three existing SQLAlchemy warnings. Dependency, migration and whitespace checks passed.
No hosted API call, deployment, commit, push, SDK modification or schema change occurred.

## Final submission documentation review, 26 December 2026

OpenAI Codex reviewed routes, MCP signatures, models, checked-in evaluation evidence and prior development notes. It revised the README, architecture, development plan and this attribution record and prepared SUBMISSION.md. It checked local Git history and tracked content for credential patterns without publishing matches. No application logic, hosted configuration or evaluation scoring was changed. No new automated suite, live evaluation or deployment was performed in this review.

The owner reports successful hosted MCP initialization, discovery of eight tools, authenticated search and cart operations, natural-language ordering, budget enforcement, explicit approval, placement, tracking, cancellation and confirmation replay rejection. History showed no duplicate order. These observations predate the 26 December 2026 4:29 PM IST redeployment at `0e1850b` after JWT signing secret rotation. Fresh authentication, private demo access and final incognito checks remain pending.
