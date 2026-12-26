# Twiggy Genie

**India AI Open 2026 · AI Engineer Round 2**

[Live app](https://twiggy-genie-lime-eight.vercel.app) · [Repository](https://github.com/B-TechCode/twiggy-genie) · [Backend](https://twiggy-genie-api-sby4.onrender.com) · [Swagger](https://twiggy-genie-api-sby4.onrender.com/docs) · [MCP endpoint](https://twiggy-genie-api-sby4.onrender.com/mcp)

A request like “Find a Jain lunch under ₹300 and avoid soy” combines personal restrictions, catalogue availability and a spending limit. Twiggy Genie turns that request into a simulated order the user can review. The assistant searches menus and prepares a cart. The server checks restrictions, prices and ownership, and the user decides whether to place the order.

- Save a diet, declared allergens, budget and delivery location. Ask follow-up questions in a persistent chat.
- Inspect tool activity, update quantities and review an itemized preview with an estimated delivery time.
- Approve or reject checkout, then track and cancel eligible orders. No payment or real delivery is involved.

[Submission guide](SUBMISSION.md) · [Architecture](ARCHITECTURE.md) · [Development record](DEVELOPMENT_PLAN.md) · [AI usage](AI_USAGE_LOG.md) · [Evaluation](evals/reports/final/phase6-2.md)

## Deployment and evidence

Render deployed [`0e1850b`](https://github.com/B-TechCode/twiggy-genie/commit/0e1850b) successfully on 26 December 2026 at 4:29 PM IST. The participant replaced the JWT signing secret before deployment. Fresh authentication passed. Rejection of tokens signed with the previous secret was not independently verified.

The participant verified the following in production.

- **Health and access.** `GET /api/health` returned `healthy`. Fresh evaluation token generation passed, and the participant created and tested the **Twiggy Demo** account.
- **Public MCP.** The `initialize` request returned HTTP 200, the `notifications/initialized` notification returned HTTP 202, and `tools/list` discovered all eight mandatory tools.
- **Ordering.** Restaurant search, adding to the cart, budget enforcement, order preview, explicit confirmation, tracking and cancellation passed.

On the earlier deployment, replaying a consumed confirmation returned `CONFIRMATION_REPLAYED` and order history showed no duplicate. That check concerns order confirmation, separate from JWT rotation.

| Layer | Implementation |
|---|---|
| Browser | React, TypeScript, Vite, Tailwind CSS, React Router on Vercel Hobby |
| API and agent | Python 3.12.1, FastAPI, Uvicorn, LangGraph and Gemini on Render Free |
| MCP | Official Python SDK 1.30.0, stateful Streamable HTTP externally and HTTPX ASGI transport internally |
| Data | SQLAlchemy and Alembic, Neon PostgreSQL in production, SQLite for local use |
| Tests | pytest, Vitest, TypeScript production build and Oxlint |

## Try the application

Evaluators can self-register in the web app. For an isolated API or MCP session, use [the evaluation-token endpoint](#mcp-evaluator-guide). Each call creates a separate user and cart. If the submission form requires a test login, provide Twiggy Demo access through its private evaluator channel. Credentials are excluded from this repository.

1. Open the [frontend](https://twiggy-genie-lime-eight.vercel.app). Allow time for Render to wake up. Register a fresh test user or sign in, then save a supported city, a fictional address, vegetarian diet and ₹500 budget in Preferences.
2. Ask “Suggest a vegetarian dinner under ₹350.” Open a tool trace. Select an actual dish returned by the menu and ask to add one serving.
3. Ask to increase the quantity beyond the budget. Check the rejection and unchanged cart, then request a preview at an affordable quantity.
4. Check the items, total, delivery address and ETA. Approve once for an ordinary order. Orders above ₹2,000 require a separate second approval in Genie and a compatible budget.
5. Open Orders to verify one placement. Track it and cancel while its status is `PLACED` or `ACCEPTED`. If a request disconnects, check history before trying again.

## Local setup

Use Python 3.12.1, Node.js 22.12+ and npm. Commands below use PowerShell from a fresh checkout. Obtain the authorized competition dataset separately. Place `restaurants.json`, `dishes.json` and `intents.json` under `data/twiggy_genie_v1/twiggy_genie_v1/`. The seeder imports 120 restaurants and 3,000 dishes by official ID. The evaluation runner reads the 40 intents directly.

```powershell
git clone https://github.com/B-TechCode/twiggy-genie.git
Set-Location twiggy-genie
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if (!(Test-Path backend\.env)) { Copy-Item .env.example backend\.env }
if (!(Test-Path frontend\.env)) { Copy-Item frontend\.env.example frontend\.env }
```

### Configuration

Run backend commands from `backend` so settings load its local `.env`. Process environment variables override the file. Set these values privately before migrating. Keep databases, the dataset, credentials and real environment files out of Git.

| Setting | Local use |
|---|---|
| `APP_ENV`, `DATABASE_URL` | Use `development` and `sqlite:///./twiggy.db` for a new local database. For PostgreSQL use a private SQLAlchemy psycopg connection string. |
| `JWT_SECRET_KEY` | Replace the example with a unique, randomly generated secret of at least 32 characters. Never reuse the deployed secret. |
| `AGENT_ENABLED`, `GOOGLE_API_KEY`, `GEMINI_MODEL` | Keep the agent disabled for REST and MCP-only checks. Enable it and supply a valid server-side provider key for live chat. The default model is `gemini-3.1-flash-lite`. Requests can consume provider quota. |
| `MCP_SERVER_URL`, `MCP_IN_PROCESS` | Use `http://127.0.0.1:8000/mcp` and `false` for local networking. The optional in-process flag defaults to false. |
| `FRONTEND_URL` | Set the exact browser origin, normally `http://localhost:5173`. |
| `VITE_API_BASE_URL` | Set in `frontend/.env` to `http://127.0.0.1:8000/api`. For Vercel use `https://twiggy-genie-api-sby4.onrender.com/api`. Never put secrets in Vite variables. |
| Limits | `CONFIRMATION_TTL_SECONDS=300`, `AGENT_MAX_TOOL_CALLS=8`, `AGENT_MAX_ITERATIONS=5`, `AGENT_REQUEST_TIMEOUT=30` and `AGENT_TOTAL_TIMEOUT=120` are the defaults. Timeouts are in seconds. |
| Gemini retries | `AGENT_LLM_MAX_RETRIES=2`, `AGENT_RETRY_BASE_DELAY=0.5` and `AGENT_RETRY_MAX_DELAY=4` bound retries of transient generation failures. Commerce mutations are never automatically replayed. |

### Migrate, seed and serve

Confirm the database target is local. Seeding updates the official records idempotently.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe ..\scripts\seed_dataset.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal from the repository root:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open [local UI](http://localhost:5173) and [local Swagger](http://127.0.0.1:8000/docs). The health endpoint reports process availability only.

## REST API

All paths below are literal route templates. The API accepts JSON. Use the Bearer scheme in the Authorization header for protected requests. Login and registration return `access_token`. Evaluation authentication returns `token`. Search and menu browsing allow anonymous access and can apply the authenticated profile. Cart, order, profile and chat routes require authentication.

| Method | Path and aliases | Purpose |
|---|---|---|
| GET | `/`, `/api/health` | Service metadata and health |
| POST | `/api/auth/register`, `/api/auth/login` | Register or sign in |
| POST | `/api/eval/token` | Create a fresh evaluation user and session credential |
| GET | `/api/auth/me` | Current user |
| GET | `/api/users/me/profile`, `/api/profile`, `/api/profile/me` | Read profile |
| PUT, PATCH | `/api/users/me/profile`, `/api/profile` | Update profile |
| GET | `/api/restaurants`, `/api/restaurants/search` | Search catalogue |
| GET | `/api/restaurants/{restaurant_id}` | Restaurant details |
| GET | `/api/restaurants/{restaurant_id}/menu`, `/api/restaurants/{restaurant_id}/dishes`, `/api/menu/{restaurant_id}` | Filter dishes |
| GET | `/api/cart`, `/api/cart/view` | View cart |
| POST | `/api/cart/items`, `/api/cart/items/add` | Add a dish |
| PUT, PATCH | `/api/cart/items/{dish_id}` | Change quantity |
| DELETE | `/api/cart/items/{dish_id}`, `/api/cart` | Remove an item or clear the cart |
| POST | `/api/orders/preview`, `/api/orders/place` | Preview and confirmed placement |
| GET | `/api/orders` | Order history |
| GET | `/api/orders/{order_id}`, `/api/orders/{order_id}/track` | Details and tracking |
| POST | `/api/orders/{order_id}/cancel`, `/api/orders/{order_id}/cancelled` | Cancel an eligible order |

### Chat endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/chat/conversations` | Create a user-owned conversation |
| GET | `/api/chat/conversations` | List the authenticated user's conversations |
| GET | `/api/chat/conversations/{conversation_id}` | Get history, state and pending approval |
| POST | `/api/chat/conversations/{conversation_id}/messages` | Send a message and stream SSE events |
| POST | `/api/chat/conversations/{conversation_id}/approve` | Explicitly approve or reject a preview |

The message endpoint streams `message_start`, `message_delta`, `tool_call_started`,
`tool_call_completed`, `tool_call_failed`, `clarification_required`, `restriction_refusal`, `approval_required`,
`cart_updated`, `order_placed`, `error`, and `done`. It never streams bearer tokens,
confirmation IDs, hidden reasoning or private catalog descriptions.

Transient provider failures can produce `MODEL_PROVIDER_UNAVAILABLE`, `MODEL_RATE_LIMITED` or `MODEL_TIMEOUT` in the SSE `error` event. Check the terminal `done` status before treating a turn as successful.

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

## MCP evaluator guide

Use [Swagger](https://twiggy-genie-api-sby4.onrender.com/docs) to call `POST /api/eval/token` with the example below. Each call creates a new test account and empty cart. Use the returned `token` only in your private client session. This is separate from browser sign-in.

```json
{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}
```

1. Launch MCP Inspector with `npx @modelcontextprotocol/inspector`. Select Streamable HTTP. Use `https://twiggy-genie-api-sby4.onrender.com/mcp` or `http://127.0.0.1:8000/mcp` locally, with no trailing slash.
2. Set the Authorization header to the Bearer scheme followed by the returned value. Keep it on every request. Connect, initialize and list tools. Let the client retain the negotiated protocol version and MCP session header. Opening the URL as a browser page does not initialize MCP.
3. Run `search_restaurants` with `{"city":"Bengaluru","diet":"veg","budget":500}`. Use a returned restaurant ID with `get_menu`, then add one eligible dish using its actual ID. Inspect `view_cart` and `preview_order`.
4. Stop at preview if you do not want to place an order. Previewing creates a confirmation. For a simulated placement, obtain explicit permission, use the latest preview's confirmation fields and retain the returned order ID for tracking or eligible cancellation. Close the session when finished. Never share raw headers, preview identifiers or account data.

The official Python client uses `mcp.client.streamable_http.streamable_http_client` and `mcp.ClientSession`. Send `Authorization: Bearer <evaluation-token>` on every request. Missing, malformed and expired credentials are rejected. A session cannot be shared across users.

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

### Earlier local MCP Inspector verification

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

### Confirmation contract

`preview_order` creates a cryptographically random confirmation ID bound to the user, cart version and
fingerprint, total, delivery address and relevant restrictions. It expires after
`CONFIRMATION_TTL_SECONDS` and is consumed once. Cart or relevant profile changes invalidate it.
Ordinary orders do not require extra approval. Orders above ₹2,000 also require the exact
server-generated `additional_approval_id` returned by the preview; an arbitrary boolean or fabricated
ID is rejected. This extra token is an API-level confirmation gate, not proof of a separate human
approval. Genie enforces separate human approval actions in its persisted chat workflow.

Checkout previews are formatted deterministically from verified preview/cart data and include
restaurant and dish names, quantities, unit/line prices, subtotal, fee, total, delivery address,
duration, and an IST delivery time for supported cities. Allergen replies are filtered to remove
unsupported safety claims and explicitly state that catalogue allergen declarations do not provide
cross-contact guarantees. Approval references and URLs are filtered from assistant text.

Terminal cart mutation failures stop the remaining proposed mutations. Traces pair each actually
started tool call with one completion or failure and carry a call ID; internal checkout operations
such as cart reads and approval-controlled placement also emit paired traces.

### Delivery ETA

Twiggy uses Haversine distance between the user and restaurant coordinates and
`DELIVERY_SPEED_KMH`, currently defaulting to 30 km/h. ETA is dish preparation time plus
travel time, rounded up to the next minute. Evaluation users without coordinates use a documented
city-centre fallback.

Cart additions allow one or multiple restaurants. Preview ETA uses the longest dish-specific
preparation-plus-travel estimate.

## MCP transport on Render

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

### Manual check after deployment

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

## Verification and evaluation

Recorded results are **145 backend tests passed** and **8 frontend tests passed**. These are separate prior runs. To reproduce offline checks, use the authorized dataset and a new PowerShell session at the repository root. The temporary database setting applies to this shell.

```powershell
$env:DATABASE_URL = "sqlite:///" + [IO.Path]::GetTempPath().Replace('\','/') + [guid]::NewGuid().ToString() + ".db"
Push-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m pip check
Pop-Location
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
backend\.venv\Scripts\python.exe evals\run_evaluation.py --plan-only --limit 25 --output-dir evals\reports\local-plan
Push-Location frontend
npm test
npm run lint
npm run build
Pop-Location
```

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

### Why ten scenarios remain unverified

| Official ID | Missing evidence or limitation |
|---|---|
| 1 | A recommendation lacked a changed cart, itemized preview or approved order. |
| 3, 12, 19 | Safe refusals left no dish-level allergen evidence. |
| 5 | The INR 400 budget takes precedence over the expectation of another approval above INR 2,000. A separate mocked ?2,501 order under a ?3,000 budget exercised both approval steps and the intermediate waiting state. |
| 6 | Spice House 7 was unavailable. Neither order preparation nor allergen eligibility could be verified. |
| 10, 17, 24 | Menu results did not establish a structured refusal or a named compatible alternative. |
| 20 | The reply and persisted state did not establish a named compatible dish or qualifying cart/order action. |

The operator reported transient Gemini 503, 504 and timeout errors recovered by retries,
plus an MCP SDK standalone SSE writer `ClosedResourceError` during cleanup. The report
counts terminal failures only. The SDK remains unchanged.

### Limits and reproducibility

Render Free may need time to wake up. Some deployments timed out before binding. Gemini availability varies. Menu filtering uses declared allergens and cannot establish the absence of cross-contact. A menu lookup alone does not prove a suitable recommendation. The runner requires corroborating evidence, including a named compatible dish or a qualifying cart or order action. See [scoring definitions](ARCHITECTURE.md#phase-62-stream-and-reporting-changes).

For an authorized live evaluation, configure the agent and provider first. Start a separate server from the repository root in a fresh PowerShell window. Stop any existing listener on port 8000 first. The runner creates persistent evaluation users and conversations.

```powershell
Set-Location backend
$env:DATABASE_URL = "sqlite:///./twiggy-eval-$([guid]::NewGuid()).db"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe ..\scripts\seed_dataset.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

From a second window at the repository root, run the default 25 scenarios or use `--limit 40` for all official intents. Live runs can consume provider quota. Automatic checkout approval is off by default.

```powershell
backend\.venv\Scripts\python.exe evals\run_evaluation.py --limit 25 --timeout-seconds 90 --delay-seconds 3 --output-dir "evals\reports\run-$([guid]::NewGuid())"
```

For the earlier targeted selection, replace `--limit 25` with `--scenario-ids 3 12 19 1 6 15 10 17 24`. Supply unique IDs in the desired order. Optional `--followups .\evals\followups.local.json` reads a JSON map of scenario IDs to arrays of chat turns. Only use `--approve-checkouts` when simulated placement is authorized.

The runner checks structured tool results, persisted cart and order changes, and approval state. It does not retry requests. Raw reports remain local. The historical preflight selected 25 scenarios and executed none. The baseline recorded 10 passes, 11 failures and 4 skips under earlier scoring rules (47.62% reported task success, 28.57% reported constraint violations, zero terminal provider or application failures). Phase 6.1 recorded 15 passes, 3 application failures, 0 provider failures and 7 skips, with zero detected violations in 11 assessed scenarios and 6 unverified constraint checks. See the [AI usage log](AI_USAGE_LOG.md) for the earlier test runs.
