# Twiggy Genie Architecture

## Transport layers

```mermaid
flowchart LR
    UI[React Vite frontend] --> Auth[Bearer-authenticated FastAPI APIs]
    UI --> Chat[Authenticated FastAPI chat API]
    Auth --> REST[Existing REST API]
    User[Authenticated user] --> Chat
    Chat --> Graph[LangGraph Genie runtime]
    Graph --> Intent[Deterministic approval and latest-order routing]
    Intent --> Approval[Owner-bound persisted approval state machine]
    Graph --> MCPClient[Authenticated MCP client]
    MCPClient --> MCP[FastMCP Streamable HTTP /mcp]
    MCP --> Services[Shared commerce services]
    REST --> Services
    Services --> Guardrails[Diet, allergen, budget, ownership, confirmation guardrails]
    Services --> DB[(SQLAlchemy database)]
    Guardrails --> DB
    Approval --> DB
```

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
supports every event in the backend chat contract and presents only safe tool names/status/summary.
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
For Genie chat, a separate authenticated user approval endpoint is mandatory before the server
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
