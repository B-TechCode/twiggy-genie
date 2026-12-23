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

## Phase 3 scope (not started)

After explicit approval, implement the required MCP tools by reusing the commerce service and
guardrail logic: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`,
`place_order`, `track_order` and `cancel_order`. The current REST routes do not implement MCP.

## Shared commerce architecture (Phase 2.9)

The REST routes validate HTTP inputs and authenticate requests, then call ordinary Python functions
in `backend/app/services/commerce.py`. Those services receive a SQLAlchemy session and an
authenticated `User` object (never a client-supplied user ID), enforce ownership and business
guardrails, and coordinate persistence. `CommerceError` is the transport-neutral domain error;
the REST layer maps it to the existing HTTP status and response shape.

```mermaid
flowchart LR
    REST[FastAPI REST routes] --> Shared[Shared commerce services]
    MCP[Future MCP server - not implemented] -. reuses .-> Shared
    Genie[Future Genie agent - not implemented] -. invokes through trusted orchestration .-> Shared
    Shared --> Guardrails[Diet, allergen, budget and availability guardrails]
    Shared --> Repositories[SQLAlchemy queries and transaction coordination]
    Guardrails --> Repositories
    Repositories --> DB[(SQLite locally / PostgreSQL-compatible schema)]
```

Implemented service entry points are `search_restaurants`, `get_menu`, `add_to_cart`,
`view_cart`, `preview_order`, `place_order`, `track_order` and `cancel_order`. Cart update,
removal, clearing and order history also use the shared service module. No MCP SDK, MCP tools,
agent orchestration or LLM integration is implemented in Phase 2.9.

For orders above ₹2,000, the current REST contract still requires the server-generated
`additional_approval_id`. The service also exposes an internal `HighValueApprovalPolicy` seam for
future orchestration. Phase 4 must implement that policy using separately persisted, explicit user
approval; the LLM must not create approval from catalogue text or its own reasoning. Neither the
current ID nor this refactoring represents completed human-consent workflow.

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

### Phase 2 verification

- 31 Phase 1, Phase 2 and Phase 2.9 tests pass in the current backend suite.
- Isolated SQLite migration upgrade/downgrade/upgrade passes; a populated Phase 1 schema was upgraded through Phase 2 with 120 restaurants and 3,000 dishes preserved.
- `alembic check` reports no migration drift; `pip check` reports no broken requirements.
- The development SQLite database is at revision `714be8fc12a1` and contains 120 restaurants and 3,000 dishes.
- PostgreSQL runtime compatibility is not verified because credentials are not configured.
- Phase 3 has not started; this document does not authorize proceeding.
