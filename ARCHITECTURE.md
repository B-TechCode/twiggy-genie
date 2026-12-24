# Twiggy Genie Architecture

## Transport layers

```mermaid
flowchart LR
    UI[Future React frontend] --> Chat[Authenticated FastAPI chat API]
    User[Authenticated user] --> Chat
    Chat --> Graph[LangGraph Genie runtime]
    Graph --> Intent[Deterministic approval and latest-order routing]
    Intent --> Approval[Owner-bound persisted approval state machine]
    Graph --> MCPClient[Authenticated MCP client]
    MCPClient --> MCP[FastMCP Streamable HTTP /mcp]
    MCP --> Services[Shared commerce services]
    REST[Existing REST API] --> Services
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
