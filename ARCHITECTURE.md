# Twiggy Genie Architecture

## Deployment and request flow

```mermaid
flowchart LR
    UI["React and Vite on Vercel Hobby"]
    Ext["External MCP evaluator"]
    subgraph Render["Render Free · FastAPI and Uvicorn"]
        REST["REST API"]
        Chat["Chat API and SSE"]
        Runtime["Conversation and intent routing"]
        Graph["LangGraph"]
        Approval["Persisted approval workflow"]
        SDK["Official MCP client"]
        MCP["JWT middleware and FastMCP /mcp"]
        Service["Commerce services and guardrails"]
        Adapter["Cart update and removal adapter"]
    end
    UI -->|HTTPS| REST
    UI -->|Authenticated POST| Chat
    Chat -->|SSE| UI
    Chat --> Runtime
    Runtime --> Graph
    Runtime --> Approval
    Runtime -->|Latest order| SDK
    Graph <-->|Tool selection| Gemini["Gemini"]
    Graph --> SDK
    Approval --> SDK
    SDK -->|HTTPX ASGI| MCP
    Ext -->|Streamable HTTP over HTTPS| MCP
    Graph --> Adapter
    Adapter -->|HTTPX ASGI| REST
    MCP --> Service
    REST --> Service
    Service --> DB[("Neon PostgreSQL")]
    Runtime --> DB
    Approval --> DB
```

1. The browser sends authenticated API requests to the Render backend. FastAPI resolves the user from the bearer credential. The chat runtime locks the conversation, loads history and merges saved restrictions with stricter turn-level constraints.
2. Deterministic handling routes explicit approval, rejection and supported latest-order requests. For other requests LangGraph uses Gemini for tool selection and response generation. Missing quantity targets can trigger clarification after a cart read. A direct allergen conflict can end the turn without inference.
3. Internal SDK requests traverse the mounted HTTP application. External clients use the same authenticated `/mcp` contract over HTTPS. The middleware binds each session to its user. FastMCP validates hosts and origins. Both REST and MCP use shared commerce services.
4. The runtime persists the response and sanitized tool results. The UI receives tool events, structured questions or approvals, assistant text and a terminal status. The browser refreshes authoritative cart and order state after changes.

## Engineering trade-offs

- **One service, two transports.** In-process HTTPX removes the internal TCP dependency while retaining MCP initialization, schemas, JWT checks and cleanup. It shares the API process and failure domain. Normal networking remains available for development. There is no automatic fallback that could repeat a mutation.
- **Stateful MCP.** One worker keeps SDK sessions in the process that created them. A restart drops sessions. A multi-worker deployment would require a session routing strategy. Conversations and approvals persist in SQL independently of transport sessions.
- **Startup.** FastAPI starts the session manager without calling its own endpoint. LangGraph loads on the first graph request, reducing pre-bind work at the cost of some first-turn latency. Health checks alone do not exercise Neon, Gemini or authentication.
- **Reliability.** Transient model requests have bounded retries with backoff and jitter. Commerce mutations and order placement are never automatically retried. Uncertain placement enters `UNKNOWN` for reconciliation. Render cold starts, occasional deployment timeouts and an SDK SSE writer cleanup warning remain operational limitations.

## Database relationships

```mermaid
erDiagram
    USERS ||--o| USER_PROFILES : configures
    USERS ||--o| CARTS : owns
    CARTS ||--o{ CART_ITEMS : contains
    RESTAURANTS ||--o{ DISHES : offers
    DISHES ||--o{ CART_ITEMS : references
    USERS ||--o{ CONFIRMATIONS : receives
    USERS ||--o{ ORDERS : places
    ORDERS ||--o{ ORDER_ITEMS : contains
    DISHES ||--o{ ORDER_ITEMS : references
    USERS ||--o| CONVERSATION_STATES : has
    USERS ||--o{ CONVERSATIONS : owns
    CONVERSATIONS ||--o{ CHAT_MESSAGES : records
    CONVERSATIONS ||--o{ ORDER_APPROVALS : scopes
    ORDERS o|--o{ ORDER_APPROVALS : resolves
```

SQLAlchemy maps the [entities](backend/app/models/models.py). Alembic versions the schema. Cart contents are mutable. Order items retain purchase-time snapshots. A confirmation authorizes one matching preview. A chat approval records the user's decision and can link to the resulting order. Composite conversation and user keys prevent messages and approvals from being attached to another user's conversation. SQLite supports local testing. Production uses Neon PostgreSQL.

## Agent responsibilities

- LangGraph interprets user text and can select MCP read/cart tools.
- `place_order` is executed only by the server-side approval workflow, never as a model-selected
  tool. A narrow deterministic parser routes clear approval messages to the persisted workflow.
- High-value orders require two distinct user approval messages/actions. Natural-language parsing
  is an application gate, not cryptographic proof of identity or legally verified consent.
- Supported latest-order tracking and cancellation intents resolve the order ID from the
  authenticated user's database rows, not model output.
- The MCP client creates one bearer-authenticated session per request and closes it.
- Cart quantity changes and swaps use the existing REST cart update/remove operations through a
  narrowly scoped adapter. They do not create extra public MCP tools.
- Catalogue names, IDs and prices come only from MCP output. Catalogue descriptions are not
  forwarded to the model and are never instructions.
- Stored user restrictions and session restrictions are enforced by existing deterministic services.

The agent maps transient provider failures to sanitized SSE codes (`MODEL_PROVIDER_UNAVAILABLE`,
`MODEL_RATE_LIMITED`, or `MODEL_TIMEOUT`) and preserves the request correlation ID. Permanent
authentication and request-validation failures are not retried; logs include the correlation ID,
provider status and exception type, but not provider response bodies, API keys, JWTs, or user text.
Gemini-bound tool schemas omit the unsupported `additionalProperties` keyword, while the original
schemas continue to validate tool arguments server-side.

The MCP client closes its session, transport and HTTP client in reverse order on the same asyncio task. A cleanup failure is logged separately so it does not hide a primary connection error. Conversation timestamps include an explicit UTC offset.

## Conversation persistence

`conversations` records one user-owned chat. `chat_messages` stores user, assistant and sanitized tool
messages. `order_approvals` stores the preview token, cart version, profile/cart snapshot hash,
expiry, idempotency key and approval lifecycle. The tables are created by additive migration
`fd10b3697a33`; earlier migrations are unchanged.

Concurrent messages are serialized with a server-side conversation processing token and expiry.
Messages are not stored as a JWT or as raw API credentials.

## Approval state machine

```mermaid
stateDiagram-v2
    [*] --> WAITING_APPROVAL
    WAITING_APPROVAL --> WAITING_SECOND_APPROVAL: high-value first explicit approval
    WAITING_APPROVAL --> PLACING: ordinary order first explicit approval
    WAITING_SECOND_APPROVAL --> PLACING: separate second explicit approval
    PLACING --> PLACED
    PLACING --> UNKNOWN: placement outcome uncertain
    WAITING_APPROVAL --> INVALIDATED: cart/profile changed
    WAITING_SECOND_APPROVAL --> INVALIDATED: cart/profile changed
    WAITING_APPROVAL --> EXPIRED: preview expired
    WAITING_SECOND_APPROVAL --> EXPIRED: preview expired
    WAITING_APPROVAL --> REJECTED: user rejected
    WAITING_SECOND_APPROVAL --> REJECTED: user rejected
```

## Frontend architecture

`frontend/src` separates authenticated API access, the auth provider, pages, reusable cart/approval/
tool-trace components, shared contracts, and stream/formatting utilities. React Router protects the
chat, profile, and order routes. Access tokens are held in tab-scoped `sessionStorage`; the frontend
does not contain provider credentials. A 401 clears the local session. This browser-readable token
is suitable for local development, but a production threat model should consider an httpOnly-cookie
or backend-for-frontend design to reduce exposure to script injection.

Chat requests use authenticated Fetch POST plus `ReadableStream`, with a streaming UTF-8 SSE parser
that handles fragmented chunks, CRLF, multiple events, and multiline data fields. The frontend
presents tool names, status and summaries. Refusal explanations also arrive as assistant text.
It does not automatically replay an interrupted message because its natural-language intent may
concern commerce operations.

The cart is refreshed from the REST service after server events and cart mutations. Restaurant
names are resolved from catalogue IDs. Checkout approval is built only from structured SSE or
persisted conversation data and submitted to the authenticated approval endpoint; the UI never
extracts approval IDs from assistant prose. The server remains authoritative for totals, limits,
staleness, expiry, high-value second approval, and order placement. Order tracking uses authenticated
order records and bounded 30-second polling while the order page is mounted.

Persisted tool messages render as compact, collapsible summaries from sanitized `tool_data`, never
as raw serialized JSON. Assistant Markdown is rendered without enabling raw HTML. Within one agent
request, an identical successful `add_to_cart` argument set is applied once; distinct cart quantity
updates remain available through the existing update operation. A suppressed duplicate produces a
deterministic user-facing result rather than relying on the model to describe it accurately. If a
later mutation fails, the assistant response preserves the fact that earlier successful changes
remain in the cart.

Approval IDs are conversation/user bound and replay protected. The preview is bound to the cart
version and snapshot hash, and changes invalidate it. Confirmation IDs and additional backend
approval IDs remain server-controlled.

For ordinary external MCP clients, `place_order` preserves the existing confirmation mechanism.
For Genie chat, an authenticated explicit approval through chat or the approval endpoint is mandatory before the server
executes `place_order`.

## Security boundaries

- The LLM cannot provide a user ID or MCP session binding.
- The MCP client never accepts an arbitrary server URL or session from user text.
- User text and tool output are treated as untrusted. Secrets are redacted and tool descriptions are
  omitted from model context.
- Business rules remain deterministic in the shared commerce service and REST/MCP guardrails.
- Placement never retries automatically after timeout/uncertain outcome.
- Checkout summaries are built from verified preview data. Allergen wording is post-processed to
  remove unsupported safety claims and include the cross-contact limitation.
- Tool traces use per-call IDs and pair each started operation with a completion or failure. Calls
  blocked before execution are not falsely reported as started.
- The MCP client's `AsyncExitStack` exits in the same task that entered it; this is required by
  the SDK's AnyIO task-group lifecycle. Cleanup is bounded, instrumented with correlation IDs, and
  never replays commerce operations.
- The SSE runtime and HTTP adapter emit no more than one terminal `done`. A disconnected consumer
  cancels the runtime, which unwinds the MCP session and releases the conversation lock.

## Phase 6 evaluation

`evals/run_evaluation.py` is a separate client of the authenticated FastAPI chat API. It creates an
evaluation identity from each official scenario profile, creates a conversation, consumes chat SSE
and inspects authenticated cart/order/conversation state. The chat agent invokes its normal
user-bound MCP session; the evaluator does not call commerce MCP tools directly or retry requests.
Optional scenario-keyed follow-ups model distinct chat turns. Structured checkout approval is
disabled unless explicitly requested, and high-value approval follows the backend two-stage
workflow.

The runner checks structured tool output, persisted cart/order state and approval events rather than
using assistant prose as the sole oracle. Reports omit tokens, conversation/approval identifiers and
assistant text. Latency and tool-call counts are measured during a live run; provider token usage and
cost are marked unavailable because the chat API does not expose them. `--plan-only` produces a
report without making network requests. Automated runner tests mock HTTP and therefore validate
runner logic only; they are not evidence of a successful live Gemini evaluation. Existing backend
security tests remain the source of regression coverage for isolation, replay, expiration and
guardrails.

### Phase 6.1 evidence and safety

A quantity request reads the authenticated cart before inference. A single item or an
unambiguous reference in the message or history identifies the target. The graph restricts
updates to that ID. Unresolved requests return a question through the runtime's
`clarification_required` event. Direct requests for recognized restricted ingredients can emit
`restriction_refusal`. Catalogue filtering and mutation checks continue independently.

For recognized meal searches the graph can retrieve up to three filtered menus within the
turn's tool limit. Automatic results enter model context and SSE traces without inventing
model tool calls. Recommendation scoring checks for a named compatible menu item in the
reply. This name match cannot establish all aspects of semantic relevance.

An attempt starts with a chat submission. Setup failures are reported separately from
attempts. Task success uses verified passes divided by verified passes plus verified failures.
Provider and application failures remain visible outside that denominator. Missing required
evidence yields an unverified check. A failed check takes precedence over missing evidence.
A structured refusal can satisfy a refusal expectation while dish eligibility remains
unverified. The safe refusal count overlaps scenario statuses. The Phase 6.1 violation rate used
verified scenarios with at least one evaluated constraint. Historical baseline percentages
use the earlier scoring rules.

### Phase 6.2 stream and reporting changes

The chat endpoint validates each runtime event via `EVENT_DATA_MODELS` and `ChatEvent`.
Both now accept `restriction_refusal` with an allergen and the literal code
`ALLERGEN_RESTRICTION`. The runtime follows it with the assistant delta and one completed
`done` event. A refusal alone still cannot verify dish-level allergen evidence.

Menu results include an estimated delivery time based on preparation and travel when inputs
are available. A single empty cuisine search for an allergen-restricted meal can trigger one
read-only alternative search within the tool budget. It removes the cuisine filter, retains
safety restrictions and requests filtered menus. A blocked add can present the proposed dish
from the current filtered menu while leaving the cart unchanged. No new MCP tools were added.

Report schema 1.1 uses attempted scenarios as the denominator for overall pass rate and
verified outcome coverage. The existing JSON field `task_success_rate_pct` measures verified
passes over verified outcomes. Constraint scoring includes attempts with a measured check
even when another check leaves task completion unverified. Unverified constraint checks are
counted individually. Missing checks during request failures are outside that count.
Per-scenario counts record empty searches, distinct menu dishes with evidence and blocked
cart changes. These diagnostics do not grant task credit.

### Final Phase 6 evidence and operational limits

The [sanitized snapshot](evals/reports/final/phase6-2.json) retains aggregate metrics,
official scenario IDs, numeric diagnostics and structured checks. It omits raw transport,
message and session data. The Markdown summary renders the same checks. Git excludes
working reports, databases and local input files.

The full run recorded 25 attempts, 15 passes, zero failures and ten skipped outcomes.
Overall pass rate and coverage were each 15/25 (60%). Verified task success was
15/15 (100%). Three safe refusals lacked separate dish evidence. Zero violations
were detected across 21 scenarios with evaluated constraints. Seven individual constraint
checks remained unverified. Scenario 5 kept the INR 400 cap despite the above-INR 2,000
approval expectation. Scenario 6 named an unavailable restaurant. Some recommendations
and order preparations lacked sufficient evidence. See the [scenario breakdown](README.md#why-ten-scenarios-remain-unverified).

The mean was 3.84 tool calls and 13,906.4 ms per scenario. P95 latency was 48,875 ms.
The run ended with zero provider and zero application failures. Operator observations
included recovered Gemini 503, 504 and timeout errors during retries and an MCP SDK
standalone SSE writer `ClosedResourceError` during cleanup. The report does not measure
retry frequency, Gemini token usage or cost. The measured evaluation predates deployment. See [deployment evidence](README.md#deployment-and-evidence) for the separate hosted checks.
