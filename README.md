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
Phase 4 LangGraph, Gemini integration and the Genie frontend are not implemented.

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
