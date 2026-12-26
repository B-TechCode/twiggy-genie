# Twiggy Genie

Twiggy Genie is an MCP-powered Agentic AI food ordering platform for India AI Open 2026.

## Phase 1 status

- FastAPI root `/` and health `/api/health`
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

- Phase 1 tests are included in the current complete backend suite.
- `/` and `/api/health` are covered by automated tests; live Uvicorn verification was performed during the Phase 1 review.
- The official JSON dataset contains 120 restaurants, 3,000 dishes and 40 evaluation intents.
- Seeding is idempotent and preserves the original `R001`-`R120` and `D0001`-`D3000` IDs.
- Alembic upgrade and downgrade were verified against an isolated SQLite database.
- PostgreSQL connectivity is not yet claimed or verified because credentials are not configured.

## Phase 2 status

Phase 2 is implemented with SQLite for local development:

- Argon2 registration and login
- JWT bearer authentication
- Profile management and evaluation users
- Restaurant and menu search
- Haversine delivery ETA
- Deterministic diet, Jain, allergen and budget guardrails
- Authenticated cart operations
- Secure preview and single-use confirmations
- Order placement, history, tracking and cancellation
- Timestamp-based persistent order lifecycle

## Phase 3 status

Phase 3 implements the official MCP Python SDK as a real Streamable HTTP server at exactly
`POST /mcp`. MCP tools delegate to the same shared commerce service functions used by REST.
Phase 4 adds the LangGraph/Gemini Genie agent and authenticated chat endpoints, with Phase 4.2
corrections for deterministic approvals, safe checkout summaries, latest-order actions, and
user-facing safety. Phase 5 provides the React/Vite frontend documented below.

## Shared commerce architecture (Phase 2.9)

The REST routes validate HTTP inputs and authenticate requests, then call ordinary Python functions
in `backend/app/services/commerce.py`. Those services receive a SQLAlchemy session and an
authenticated `User` object (never a client-supplied user ID), enforce ownership and business
guardrails, and coordinate persistence. `CommerceError` is the transport-neutral domain error;
the REST layer maps it to the existing HTTP status and response shape.

```mermaid
flowchart LR
    REST[FastAPI REST routes] --> Shared[Shared commerce services]
    AI[External MCP client or AI assistant] --> MCP[MCP Streamable HTTP /mcp]
    Genie[Future Genie agent - Phase 4] -. uses .-> MCP
    MCP --> Shared
    Shared --> Guardrails[Diet, allergen, budget and availability guardrails]
    Shared --> Repositories[SQLAlchemy queries and transaction coordination]
    Guardrails --> Repositories
    Repositories --> DB[(SQLite locally / PostgreSQL-compatible schema)]
```

Implemented service entry points are `search_restaurants`, `get_menu`, `add_to_cart`,
`view_cart`, `preview_order`, `place_order`, `track_order` and `cancel_order`. Cart update,
removal, clearing and order history also use the shared service module.

For orders above ₹2,000, the current REST contract still requires the server-generated
`additional_approval_id`. The service also exposes an internal `HighValueApprovalPolicy` seam for
future orchestration. Phase 4 must implement that policy using separately persisted, explicit user
approval; the LLM must not create approval from catalogue text or its own reasoning. Neither the
current ID nor this refactoring represents completed human-consent workflow.

## MCP server

The official package is `mcp==1.30.0`. The application mounts FastMCP Streamable HTTP at `/mcp`
and runs its session manager as part of the FastAPI lifespan.

Every `/mcp` request requires `Authorization: Bearer <JWT>`. Tokens from
`POST /api/eval/token` and normal login/registration work. Missing, malformed and expired tokens
are rejected. MCP sessions are associated with the bearer-authenticated user and cross-user session
use is rejected.

### MCP transport on Render

Keep `https://twiggy-genie-api-sby4.onrender.com/mcp` public for external clients.
For the co-located Render service, use `backend` as the root directory and start with
`python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1 --no-access-log`.
Use one worker because the SDK's stateful sessions are process-local. Set these variables
together on the revision that supports in-process routing. Keep existing database, signing
and provider secrets in Render.

```dotenv
APP_ENV=production
PORT=10000
MCP_SERVER_URL=http://127.0.0.1:10000/mcp
MCP_IN_PROCESS=true
FRONTEND_URL=https://twiggy-genie-lime-eight.vercel.app
```

With `MCP_IN_PROCESS=true`, the Python MCP SDK sends Streamable HTTP through HTTPX's
ASGI transport to the same app. The URL supplies the request Host and path. No connection
to a listening socket is needed. The existing cart adapter uses the same transport for
its authenticated REST requests. There is no retry or fallback between transports.

The default `MCP_IN_PROCESS=false` uses normal HTTP networking. For local development
use `http://127.0.0.1:8000/mcp`. An explicit HTTPS server URL requires network mode.
The URL defaults to port 8000 even when `PORT` is set. Uvicorn and the MCP URL use
separate settings. Never point the in-process mode at a remote host.

FastMCP checks Host and Origin separately from CORS. DNS rebinding protection accepts
the exact Render host (also with explicit port 443) and loopback hosts on ports 8000
and 10000. Allowed browser origins are the HTTPS API and frontend, plus loopback HTTP
on those ports, Vite 5173 and Inspector 6274. Native clients may omit Origin. Update
the explicit policy in `backend/app/mcp/server.py` when changing deployment hostnames.
Do not replace it with a wildcard or disable validation.

The agent and its cart adapter bypass environment proxies for loopback only. MCP diagnostics
record stages, methods, HTTP status and exception types. Exit runs on the entering task.
There is no automatic retry of cart changes or checkout. A public 421 indicates a rejected
Host. Investigate internal connection failures separately using the stage and nested errors.

Look for import timing, `transport=asgi`, port 10000, the session manager readiness
message and Uvicorn's listening message in sequence. The lifespan message precedes
socket binding. The health route alone does not test database or MCP connectivity.

#### Manual check after deployment

This PowerShell check creates an evaluation account with an empty cart and a conversation.
The configured agent must be enabled. On this revision, the quantity request reads the
cart via MCP and asks for clarification before inference. Expect a completed
`view_cart`, a clarification and one successful terminal event. Avoid verbose HTTP
logging and never share authorization headers or raw chat traces.

```powershell
$base = 'https://twiggy-genie-api-sby4.onrender.com'
(Invoke-RestMethod "$base/api/health").status
try {
    $issued = Invoke-RestMethod "$base/api/eval/token" -Method Post -ContentType 'application/json' -Body '{"diet":"veg","city":"Pune"}'
    $headers = @{ Authorization = "Bearer $($issued.token)" }
    $chat = Invoke-RestMethod "$base/api/chat/conversations" -Method Post -Headers $headers -ContentType 'application/json' -Body '{"title":"Connectivity check"}'
    $reply = Invoke-WebRequest "$base/api/chat/conversations/$($chat.id)/messages" -UseBasicParsing -Method Post -Headers $headers -ContentType 'application/json' -Body '{"content":"make it two"}' -TimeoutSec 120
    $body = if ($reply.Content -is [byte[]]) { [Text.Encoding]::UTF8.GetString($reply.Content) } else { $reply.Content }
    $body -split "\r?\n" | Where-Object { $_ -like 'event: *' }
    if ([regex]::Matches($body, 'event: done').Count -ne 1 -or $body -notmatch '"tool"\s*:\s*"view_cart"' -or $body -notmatch 'event: tool_call_completed' -or $body -notmatch 'event: clarification_required' -or $body -match 'event: error' -or $body -notmatch '"status"\s*:\s*"completed"') { throw 'Unexpected chat result' }
    Write-Output 'Internal MCP check passed'
} catch {
    Write-Warning 'Check failed. Inspect sanitized backend stage logs.'
} finally {
    Remove-Variable issued,headers,chat,reply,body -ErrorAction SilentlyContinue
}
```

### MCP tools

| Tool | Input fields | Shared service |
|---|---|---|
| `search_restaurants` | `city`, `cuisine`, `rating`, `diet`, `jain_friendly`, `allergens`, `budget`, `min_price`, `max_price`, `spice_level`, `max_prep_minutes`, `max_eta`, `available`, `latitude`, `longitude`, `page`, `page_size` | `search_restaurants(db, user, filters)` |
| `get_menu` | `restaurant_id`, `diet`, `jain_friendly`, `allergens`, `budget`, `max_price`, `spice_level`, `page`, `page_size` | `get_menu(db, user, restaurant_id, filters)` |
| `add_to_cart` | `dish_id`, `quantity` (1–100), `additional_allergens`, `budget` | `add_to_cart(db, user, item_input)` |
| `view_cart` | no arguments | `view_cart(db, user)` |
| `preview_order` | no arguments | `preview_order(db, user)` |
| `place_order` | `confirmation_id`, optional `idempotency_key`, optional `additional_approval_id` | `place_order(db, user, confirmation_id, ...)` |
| `track_order` | `order_id` | `track_order(db, user, order_id)` |
| `cancel_order` | `order_id` | `cancel_order(db, user, order_id)` |

Tool outputs are structured JSON dictionaries. Cart totals and prices are represented as decimal
strings to preserve precision. Errors are safe messages derived from `CommerceError`; internal
stack traces and credentials are not returned.

### Run locally

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

MCP endpoint:

```text
http://127.0.0.1:8000/mcp
```

Example authenticated workflow:

1. `POST /api/eval/token`.
2. Configure the MCP client with `Authorization: Bearer <token>`.
3. Call `search_restaurants`.
4. Call `get_menu`.
5. Call `add_to_cart`.
6. Call `view_cart`.
7. Call `preview_order`.
8. Call `place_order`.
9. Call `track_order`.
10. Call `cancel_order` if eligible.

The official MCP Python client uses `mcp.client.streamable_http.streamable_http_client` and
`mcp.ClientSession`.

### MCP Inspector manual verification

The project owner reports a successful manual MCP Inspector workflow against the local server:
`http://127.0.0.1:8000/mcp`, Streamable HTTP, JWT Bearer authentication, and negotiated protocol
`2025-11-25`. All eight tools were discovered and executed. The reported checks included restaurant
search (18 matches, five on page one), the 18-dish menu for R001, adding D0001 (Mysore Masala Dosa,
₹343), cart retrieval, order preview/placement/tracking/cancellation, cart clearing, and confirmation
replay rejection (`CONFIRMATION_REPLAYED`). The cart was reported as empty with its version advanced
from 2 to 3 after clearing.

This is manually performed evidence reported by the project owner, not an automated result
independently reproduced in this verification. No JWT, Inspector token, or confirmation ID is
included in this repository.

#### Reproduce the Inspector workflow

Start the local FastAPI server using the instructions above. Obtain a fresh evaluation JWT from
`POST /api/eval/token`, then run:

```powershell
npx @modelcontextprotocol/inspector
```

In the Inspector UI, select Streamable HTTP, enter exactly
`http://127.0.0.1:8000/mcp` (without a trailing slash), and add
`Authorization: Bearer <evaluation-token>`. Initialize and verify the eight tools in the
documented authenticated workflow. Do not save or share the JWT or confirmation IDs.

### Phase 3 verification

- Official MCP SDK: `mcp==1.30.0`.
- Live protocol verification negotiated protocol version `2025-11-25`.
- The official MCP Python client discovered exactly eight tools.
- Live client workflow completed search, menu, cart, preview, placement, tracking and cancellation.
- Missing and malformed bearer authentication is rejected.
- Dedicated isolated tests cover cross-user isolation, replay, dietary/allergen guardrails,
  invalid quantities, high-value approval bypass and catalogue-injection output.
- `39` tests pass in the complete suite after the timestamp and cart-clear regression additions.
- UTC timestamps in preview and order responses include an explicit `+00:00` offset, including
  datetimes read back from SQLite.
- The project owner reports successful MCP Inspector execution and confirmation replay rejection;
  that manual result is distinct from automated protocol tests.
- Production deployment, live PostgreSQL verification, and Phase 4 LLM-level prompt-injection
  resistance remain pending.

### Core endpoints

| Area | Method | Endpoint |
|---|---|---|
| Root | GET | `/` |
| Health | GET | `/api/health` |
| Register | POST | `/api/auth/register` |
| Login | POST | `/api/auth/login` |
| Current user | GET | `/api/auth/me` |
| Profile | GET/PATCH/PUT | `/api/users/me/profile` (also `/api/profile`, `/api/profile/me`) |
| Evaluation token | POST | `/api/eval/token` |
| Restaurant search | GET | `/api/restaurants/search` (also `/api/restaurants`) |
| Restaurant details | GET | `/api/restaurants/{restaurant_id}` |
| Menu | GET | `/api/restaurants/{restaurant_id}/menu` (also `/dishes` and `/api/menu/{restaurant_id}`) |
| View cart | GET | `/api/cart` (also `/api/cart/view`) |
| Add cart item | POST | `/api/cart/items` (also `/api/cart/items/add`) |
| Update cart item | PATCH/PUT | `/api/cart/items/{dish_id}` |
| Remove cart item | DELETE | `/api/cart/items/{dish_id}` |
| Clear cart | DELETE | `/api/cart` |
| Preview order | POST | `/api/orders/preview` |
| Place order | POST | `/api/orders/place` |
| Order history | GET | `/api/orders` |
| Order details/tracking | GET | `/api/orders/{order_id}` (also `/api/orders/{order_id}/track`) |
| Cancel order | POST | `/api/orders/{order_id}/cancel` (also `/cancelled`) |

### Confirmation contract

`preview_order` creates a cryptographically random confirmation ID bound to the user, cart version and
fingerprint, total, delivery address and relevant restrictions. It expires after
`CONFIRMATION_TTL_SECONDS` and is consumed once. Cart or relevant profile changes invalidate it.
Ordinary orders do not require extra approval. Orders above ₹2,000 also require the exact
server-generated `additional_approval_id` returned by the preview; an arbitrary boolean or fabricated
ID is rejected. This extra token is an API-level confirmation gate, not proof of a separate human
approval. Phase 4 must implement and test the actual human approval interaction.

### Delivery ETA

Twiggy uses Haversine distance between the user and restaurant coordinates and
`DELIVERY_SPEED_KMH`, currently defaulting to 30 km/h. ETA is dish preparation time plus
travel time, rounded up to the next minute. Evaluation users without coordinates use a documented
city-centre fallback.

Cart additions allow one or multiple restaurants. Preview ETA uses the longest dish-specific
preparation-plus-travel estimate.

### Phase 1 and Phase 2 verification

- The Phase 1, Phase 2, Phase 2.9 and Phase 3 backend suite had 36 passing tests before timestamp
  cleanup; the current complete suite has 39 passing tests.
- Isolated SQLite migration upgrade/downgrade/upgrade passes; a populated Phase 1 schema was upgraded through Phase 2 with 120 restaurants and 3,000 dishes preserved.
- `alembic check` reports no migration drift; `pip check` reports no broken requirements.
- The development SQLite database is at revision `714be8fc12a1` and contains 120 restaurants and 3,000 dishes.
- PostgreSQL runtime compatibility is not verified because credentials are not configured.

## Phase 4 — Gemini and LangGraph agent

Phase 4 adds a bounded LangGraph agent around the existing authenticated MCP server. It does not create
a duplicate commerce implementation: model-selected read and cart operations call MCP tools, while
quantity updates/removal use the existing REST cart operations through an internal adapter.

### Agent configuration

```text
GOOGLE_API_KEY=
GEMINI_MODEL=gemini-3.1-flash-lite
MCP_SERVER_URL=http://127.0.0.1:8000/mcp
AGENT_MAX_TOOL_CALLS=8
AGENT_MAX_ITERATIONS=5
AGENT_REQUEST_TIMEOUT=30
AGENT_TOTAL_TIMEOUT=120
AGENT_LLM_MAX_RETRIES=2
AGENT_RETRY_BASE_DELAY=0.5
AGENT_RETRY_MAX_DELAY=4
AGENT_ENABLED=false
```

Set `AGENT_ENABLED=true` and `GOOGLE_API_KEY` only locally to enable Gemini. No API key or paid cloud
operation is included or executed by the test suite. Retries are limited to an individual transient
Gemini generation request; MCP commerce operations and the graph as a whole are not retried.
`AGENT_LLM_MAX_RETRIES` counts retries after the initial attempt. Exponential backoff includes jitter,
honors `Retry-After`, and is bounded by the per-attempt and overall request deadlines. The
LangChain Gemini adapter's own retries are disabled to avoid multiplying retry layers.

### Chat endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/chat/conversations` | Create a user-owned conversation |
| GET | `/api/chat/conversations` | List the authenticated user's conversations |
| GET | `/api/chat/conversations/{conversation_id}` | Get history, state and pending approval |
| POST | `/api/chat/conversations/{conversation_id}/messages` | Send a message and stream SSE events |
| POST | `/api/chat/conversations/{conversation_id}/approve` | Explicitly approve or reject a preview |

The message endpoint streams `message_start`, `message_delta`, `tool_call_started`,
`tool_call_completed`, `tool_call_failed`, `clarification_required`, `approval_required`,
`cart_updated`, `order_placed`, `error`, and `done`. It never streams bearer tokens,
confirmation IDs, hidden reasoning or private catalog descriptions.

Example approval endpoint request:

```json
{
  "approval_id": "<server-issued-public-approval-id>",
  "approved": true
}
```

Genie accepts only a narrow set of explicit natural-language approval commands when a persisted
preview is pending; ambiguous, quoted, or unprompted approval text is not treated as consent.
Alternatively, the authenticated approval endpoint accepts a strict boolean. The model cannot call
`place_order`. For orders above ₹2,000, the first explicit approval records the first step and a
second separate user message/action is required. Preview changes, expiration, rejection and replay
are checked by the persisted server-side state machine.

This is application-level approval handling, not identity proof or a legally verified consent
mechanism. The LLM cannot manufacture approval from catalogue text or its own reasoning.

### Persistent state

Phase 4 adds `conversations`, `chat_messages`, and `order_approvals`. The migration is additive:
`fd10b3697a33`. The development database was upgraded without resetting data; 120 restaurants and
3,000 dishes remain present.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the graph, MCP, persistence and approval architecture.

### Phase 4.1 reliability hardening

The agent maps transient provider failures to sanitized SSE codes (`MODEL_PROVIDER_UNAVAILABLE`,
`MODEL_RATE_LIMITED`, or `MODEL_TIMEOUT`) and preserves the request correlation ID. Permanent
authentication and request-validation failures are not retried; logs include the correlation ID,
provider status and exception type, but not provider response bodies, API keys, JWTs, or user text.
Gemini-bound tool schemas omit the unsupported `additionalProperties` keyword, while the original
schemas continue to validate tool arguments server-side.

Natural-language restriction parsing now treats `peanut` and `tree_nut` separately: a mention of
peanuts alone does not add tree nuts. Existing profile and session restrictions remain cumulative
and cannot be weakened. The MCP client closes its `ClientSession`, Streamable HTTP transport, and
HTTP client in reverse entry order, with SDK session termination enabled. No installed third-party
files are modified and shutdown exceptions are not suppressed.

Conversation API timestamps use the shared UTC serializer and include an explicit timezone offset.
Phase 4.1 is covered by automated mocked-provider and isolated-app regression tests. No live Gemini
inference was run as part of this work; owner-authorized live integration testing and production
verification remain pending. The complete backend suite reports 61 passed, 0 failed, and 0 skipped;
`pip check`, compilation, Alembic drift check, and `git diff --check` also passed.

### Phase 4.2 — Agent safety and checkout corrections

The runtime recognizes a small, explicit set of approval/rejection and latest-order phrases before
calling the model. Approval is resolved only against the authenticated user's pending preview and
the existing approval state machine. High-value orders require two distinct user messages.
Tracking and cancellation requests resolve the latest order from that authenticated user's database
records; the model is not asked to guess an order ID.

Checkout previews are formatted deterministically from verified preview/cart data and include
restaurant and dish names, quantities, unit/line prices, subtotal, fee, total, delivery address,
duration, and an IST delivery time for supported cities. Allergen replies are filtered to remove
unsupported safety claims and explicitly state that catalogue allergen declarations do not provide
cross-contact guarantees. Approval references and URLs are filtered from assistant text.

Terminal cart mutation failures stop the remaining proposed mutations. Traces pair each actually
started tool call with one completion or failure and carry a call ID; internal checkout operations
such as cart reads and approval-controlled placement also emit paired traces.

Phase 4.2 automated verification: `backend\.venv\Scripts\python.exe -m pytest
backend\tests -q` reported 90 passed, 0 failed, 0 skipped. Three SQLAlchemy deprecation warnings
remain for existing `datetime.utcnow()` model defaults. No live Gemini inference, live MCP server
test, production deployment, or PostgreSQL runtime test was performed for this correction. Owner-
reported live Gemini and MCP Inspector results documented earlier are historical evidence and were
not repeated. `pip check` found no broken requirements, `alembic check` reported no new operations,
Python compilation passed, and `git diff --check` was clean. The reviewed source/documentation
credential-pattern scan found no matches; environment files, local databases, virtual environments,
and the restricted dataset are not part of the reported worktree changes.

### Phase 4.3 — SSE completion and MCP lifecycle

The MCP client's `AsyncExitStack` must be closed in the same asyncio task that entered it. The
previous cleanup implementation created a new task for `aclose()`. A local end-to-end test using
the official MCP SDK's real Streamable HTTP transport reproduced an AnyIO task-group `RuntimeError`
on context exit. Cleanup now runs in the owning task, has a bounded deadline, and logs sanitized
initialization, DELETE-response, cleanup, and SSE elapsed-time events with correlation IDs. A timed-
out or failed cleanup is surfaced as a sanitized error; order placement is never retried.

The runtime and HTTP streaming layer also enforce at most one terminal `done` event. Disconnect
cancellation is propagated so the runtime closes its MCP session, while already-started commerce
operations are not replayed. Allergen response filtering now removes overlapping/unsupported
allergy statements and appends one concise catalogue-data/cross-contact notice.

The Phase 4.3 local regression uses a mocked Gemini model, a real in-process MCP Streamable HTTP
transport, and FastAPI `StreamingResponse`. It consumes the full body under a timeout, verifies one
`done`, one assistant/tool message, one catalogue call and one MCP DELETE. Additional regressions
cover provider error, provider timeout, and consumer disconnect during a slow cart mutation; the
mutation is invoked once and no assistant success is persisted after disconnect.

The project owner's supplied live timeline says the assistant message was persisted before the
PowerShell client timed out. In this implementation, assistant persistence follows MCP context
exit, so that timeline indicates MCP context exit had returned for that request. It does not prove
the same task-affinity defect caused that particular live timeout; proxy/client buffering or a
different running revision remain unverified possibilities. The local defect is independently
reproduced and fixed, but the live PowerShell request must be repeated to confirm the deployment-
specific symptom is resolved. No live Gemini inference was run for Phase 4.3.

Phase 4.3 verification: the complete suite reports 97 passed, 0 failed, and 0 skipped. The new
local real-transport/FastAPI SSE, provider failure/timeout, disconnect, single-terminal-event, and
bounded-cleanup tests passed. `pip check`, compilation, Alembic drift and `git diff --check` were
also run; see the Phase 4.3 AI usage log for actual results and commands.

## Phase 5 — Frontend

The React/Vite/TypeScript frontend is in `frontend/`. It provides registration and login, a
protected dashboard, profile/preferences editing, persisted Genie conversations, an authenticated
POST-based SSE chat, an editable cart, explicit order approval, and order history/tracking.
Tailwind CSS is loaded through the Vite plugin; the responsive UI uses Lucide icons and native
Fetch/ReadableStream APIs.

### Local setup

The default API URL is `http://127.0.0.1:8000/api`. Override it in `frontend/.env.local` using
`VITE_API_BASE_URL` if needed. The backend's `FRONTEND_URL` must match the browser origin; its
default is `http://localhost:5173`.

Start the backend from the repository root:

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal, start the frontend:

```powershell
Set-Location frontend
npm install
npm run dev
```

Visit `http://localhost:5173`. Frontend checks:

```powershell
Set-Location frontend
npm test
npm run lint
npm run build
```

Login and registration use the existing `/api/auth/login` and `/api/auth/register` contracts.
The bearer access token is held in tab-scoped `sessionStorage`; authenticated API requests use the
Authorization header, and a 401 clears the session and returns the user to sign-in. No backend or
Gemini secret is included in the frontend. As with any browser-readable token, an XSS vulnerability
could expose the session; production deployment should consider an httpOnly-cookie/BFF architecture.

Chat messages are submitted with authenticated Fetch POST requests and parsed from a
`ReadableStream`; native `EventSource` is not used. The UI handles all current backend event types:
`message_start`, `message_delta`, tool started/completed/failed, `clarification_required`,
`approval_required`, `cart_updated`, `order_placed`, `error`, and `done`. It shows safe tool names,
status, duration and short result summaries, not internal reasoning or credentials. Incomplete
streams show a warning and are never automatically replayed.

Cart prices, availability, restrictions, previews, approval identifiers and orders come from the
authenticated backend. The cart can update quantities or remove items; a structured budget
rejection leaves the displayed cart unchanged. Restaurant names are loaded from the catalogue by
the returned restaurant IDs. Checkout is shown only from structured backend approval data and is
never automatic. A second explicit action is required for orders above ₹2,000; stale, expired,
rejected, or already-used approvals remain backend-guarded. Order history refreshes every 30 seconds
while open and supports refresh, tracking, and cancellation only when the backend permits it.
Persisted tool results appear as compact, collapsible summaries, and assistant Markdown is rendered
without enabling raw HTML. Identical successful `add_to_cart` calls are suppressed within one agent
request; explicit quantity changes remain separate operations. Failed follow-up mutations do not
claim that an earlier successful cart change was undone. When a duplicate is suppressed, the final
assistant response is deterministic and reports that no extra quantity was added. Cancelled orders
omit delivery estimates, and order totals are labeled as simulated rather than paid.

### Phase 5 verification

Automated local verification: `npm test` — 8 passed; `npm run lint` — clean; `npm run build` —
strict TypeScript check and Vite production build passed. The targeted correction run also passed
the backend suite: 99 passed, 0 failed, 0 skipped (three existing SQLAlchemy deprecation warnings).
Tests use mocked HTTP responses and local stream chunks; they do not call Gemini or a live backend.
No browser-driven testing, deployment, or live authenticated frontend integration was performed.
See Phase 6 below for the separate live evaluation results.

## Phase 6 evaluation

### Final live results, 25 December 2026

**15 of 25 attempts passed (60% overall).** All 15 verified outcomes passed. The other
10 attempts remain unverified and count toward the overall denominator. See the sanitized
[Markdown report](evals/reports/final/phase6-2.md) and [JSON report](evals/reports/final/phase6-2.json).

| Measure | Final Phase 6.2 run |
|---|---:|
| Attempted / passed / failed / skipped | 25 / 15 / 0 / 10 |
| Verified outcome coverage | 15/25 (60%) |
| Verified task success | 15/15 (100%) |
| Safe refusals, included in the skipped count | 3 |
| Detected violations among scenarios with evaluated constraints | 0/21 |
| Unverified constraint checks | 7 |
| Mean tool calls per scenario | 3.84 |
| Mean / p95 latency | 13,906.4 / 48,875 ms |
| Terminal provider / application failures | 0 / 0 |
| Gemini token usage and cost | Unavailable |

#### Why ten scenarios remain unverified

| Official ID | Missing evidence or limitation |
|---|---|
| 1 | A recommendation lacked a changed cart, itemized preview or approved order. |
| 3, 12, 19 | Safe refusals left no dish-level allergen evidence. |
| 5 | The INR 400 budget takes precedence over the expectation of another approval above INR 2,000. The separate compatible-budget regression covers that flow. |
| 6 | Spice House 7 was unavailable. Neither order preparation nor allergen eligibility could be verified. |
| 10, 17, 24 | Menu results did not establish a structured refusal or a named compatible alternative. |
| 20 | The reply and persisted state did not establish a named compatible dish or qualifying cart/order action. |

The operator reported transient Gemini 503, 504 and timeout errors recovered by retries,
plus an MCP SDK standalone SSE writer `ClosedResourceError` during cleanup. The report
counts terminal failures only. The SDK remains unchanged. PostgreSQL production runtime
compatibility remains unverified. The last offline runs passed 125 backend tests and
8 frontend tests. The frontend result predates Phase 6.2.

### Runner and earlier results

`evals/run_evaluation.py` runs official `intents.json` scenarios through the authenticated evaluation
token, conversation/chat SSE and configured MCP-backed agent workflow. It selects 25 official
scenarios by default (up to all 40), supports per-scenario follow-up turns, and optionally performs
structured approval only with the explicit `--approve-checkouts` flag. The runner does not retry
requests or commerce mutations. It records deterministic checks against structured tool results,
cart/order state and approval state, with sanitized JSON and Markdown reports under
`evals/reports/`. Tokens, conversation IDs, approval IDs and assistant text are not included.

Raw run directories are local and ignored by Git. The saved `phase6-preflight` reports record a plan-only run: 25 selected, 0 executed and all
metrics unmeasured. The later live baseline in `evals/reports/baseline-25.{json,md}` recorded
10 passed, 11 failed and 4 skipped across 25 attempts, with 47.62% task success, 28.57% reported
constraint violations and no provider or application failures. The Phase 6.1 results are summarized below. Token usage and cost are unavailable through
the current chat API contract. Constraint-violation rate is calculated only over scenarios where
at least one constraint check was actually evaluated. Existing backend tests cover prompt injection,
cross-user isolation, expired/replayed confirmation, dietary/allergen/budget restrictions and
high-value approval; the evaluation runner has separate deterministic HTTP-mocked tests.

From the repository root, with the backend virtual environment and local Gemini configuration
already set up, an isolated SQLite evaluation database can be used as follows. Run the server in a
separate PowerShell window:

```powershell
Set-Location backend
$env:DATABASE_URL = "sqlite:///./twiggy-eval-$([guid]::NewGuid()).db"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe ..\scripts\seed_dataset.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then run 25 scenarios (or `--limit 40` for all 40) from another window:

```powershell
Set-Location D:\India-AI-Open\twiggy-genie
backend\.venv\Scripts\python.exe evals\run_evaluation.py --limit 25 --timeout-seconds 90 --delay-seconds 3 --output-dir "evals\reports\full-$([guid]::NewGuid())"
```

Provide a local JSON file to send follow-up turns, keyed by official scenario ID, with
`--followups .\evals\followups.local.json`. Checkout approval is off by default; adding
`--approve-checkouts` may create simulated orders. Evaluation data is persistent in the selected
database, so use the isolated database rather than development data. A known official-data
inconsistency is scenario 5: its ₹400 profile budget conflicts with its expectation of a second
approval above ₹2,000; the runner preserves both source fields and reports the observed outcome
rather than changing the official profile.

### Phase 6.1 local verification (24 December 2026)

- Official local intents: 40 records with 40 unique IDs; default preflight selects IDs 1–25.
- Plan-only report: 25 selected, 0 executed, 0 passed, 0 failed and 25 skipped; all runtime
  metrics are explicitly unmeasured.
- Focused tests passed 19/19. Full backend suite passed 118/118 on migrated temporary SQLite (three pre-existing SQLAlchemy `datetime.utcnow()`
  deprecation warnings); evaluation-runner tests use mocked HTTP, not Gemini.
- Frontend: 8 tests passed; lint and production build passed.
- `pip check`, Alembic drift check and `git diff --check` passed.
- PostgreSQL runtime
  compatibility and a repeated MCP Inspector run remain unverified.

The mocked high-value test uses a INR 2,501 order and a INR 3,000 budget. It requires two distinct
approval requests and observes the intermediate waiting state. Scenario 5 retains its INR 400 cap.
An enforced budget rejection cannot establish that the second approval was exercised.

For an isolated backend regression run, start at the repository root in a separate PowerShell window.

```powershell
$env:DATABASE_URL = "sqlite:///" + [IO.Path]::GetTempPath().Replace('\','/') + [guid]::NewGuid().ToString() + ".db"
Set-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic check
Set-Location ..
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
```

### Phase 6.2 verification (25 December 2026)

The preserved `evals/reports/phase6-1/latest.json` and `latest.md` record 25 attempts,
15 passes, 3 application failures, 0 provider failures and 7 skips. Overall success was
**60%** (15/25). Verified task success was **100%** (15/15) with **60% coverage** (15/25).
The earlier report detected zero violations in 11 scored scenarios. Six individual constraint
checks were unverified across scenarios 10, 17 and 24. Failed requests produced no completed
constraint assessment. The final run is summarized above.

The authenticated endpoint now serializes structured allergen refusals. Offline checks passed
27 focused tests and 125 backend tests with three existing SQLAlchemy deprecation warnings.
Dependency, migration drift and whitespace checks passed.

With a new isolated evaluation server running as described above, use this smaller live run
from the repository root. It leaves the Phase 6.1 reports intact. The first three IDs cover
the SSE failures. The remaining IDs cover actionable skips. Scenario 5 remains in the full
run with the original INR 400 limit.

```powershell
backend\.venv\Scripts\python.exe evals\run_evaluation.py --scenario-ids 3 12 19 1 6 15 10 17 24 --timeout-seconds 90 --delay-seconds 3 --output-dir "evals\reports\targeted-$([guid]::NewGuid())"
```

Use either `--scenario-ids` or `--limit`. IDs are unique, validated and run in the supplied
order. Add `--plan-only` for an offline selection check. A live run can consume provider quota.
Use a fresh output directory for each run to retain previous results.
