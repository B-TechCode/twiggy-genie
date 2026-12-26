# Twiggy Genie

**India AI Open 2026 · AI Engineer Round 2**

## Short description

Twiggy Genie is a conversational food-ordering assistant for the India AI Open catalogue. It uses Gemini, LangGraph and eight authenticated MCP tools to find dishes, prepare a cart and track simulated orders. Server-side checks enforce diet, declared allergens and budget. The user reviews an itemized preview and explicitly approves checkout, with a separate second approval for orders above ₹2,000.

## Evaluator links

| Resource | URL |
|---|---|
| Repository | https://github.com/B-TechCode/twiggy-genie |
| Frontend | https://twiggy-genie-lime-eight.vercel.app |
| Backend | https://twiggy-genie-api-sby4.onrender.com |
| MCP | https://twiggy-genie-api-sby4.onrender.com/mcp |
| Swagger | https://twiggy-genie-api-sby4.onrender.com/docs |

Render deployed [`0e1850b`](https://github.com/B-TechCode/twiggy-genie/commit/0e1850b) successfully on 26 December 2026 at 4:29 PM IST after the participant replaced the JWT signing secret. The health endpoint returned `healthy`. Fresh authentication and evaluation token generation passed. The participant created and tested the **Twiggy Demo** account. Invalidation of tokens signed with the previous secret was not independently verified.

## Mandatory requirement completion matrix

This matrix maps the supplied requirements to repository evidence. Final confirmation against the official submission form remains with the submitter.

| Requirement | Evidence | Status |
|---|---|---|
| Catalogue and persistence | [Idempotent seeder](scripts/seed_dataset.py), SQLAlchemy, Alembic, Neon PostgreSQL | Implemented. Authorized dataset required for local setup |
| User accounts, profile and authenticated commerce | [REST reference](README.md#rest-api), owner and session checks | Fresh authentication and demo login passed |
| Eight MCP tools using Streamable HTTP | [Tool signatures](README.md#mcp-tools), official SDK, JWT and stateful sessions | Initialize HTTP 200, initialized notification HTTP 202, all eight tools discovered |
| Natural-language agent and web UI | [Request flow](ARCHITECTURE.md#deployment-and-request-flow), React, LangGraph and Gemini | Deployed. Earlier hosted workflow verified |
| Diet, allergens, budget and approval gates | [Approval workflow](ARCHITECTURE.md#approval-state-machine), automated safety and replay tests | Implemented. Incomplete live constraint coverage |
| Placement, tracking and cancellation | Production preview, confirmation, tracking and cancellation | Passed. Replay rejection verified on the earlier deployment |
| Evaluation and engineering evidence | [JSON](evals/reports/final/phase6-2.json), [Markdown](evals/reports/final/phase6-2.md), [AI log](AI_USAGE_LOG.md) | Recorded with limitations below |
| Final evaluator access and submission | Self-registration, tested demo account and fresh evaluation tokens | Incognito check and portal handoff pending |

## Evaluator instructions

**Web.** Open the frontend and allow time for a cold start. Self-register to use your own account, or sign in with Twiggy Demo if the participant has shared access privately. In Preferences, save Bengaluru, a fictional delivery address, a vegetarian diet, a peanut restriction and a budget of INR 500 for the walkthrough.

**MCP.** Use [Swagger](https://twiggy-genie-api-sby4.onrender.com/docs) to issue a fresh evaluation identity with `POST /api/eval/token` and `{"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500}`. The evaluation account has a separate empty cart. In MCP Inspector choose Streamable HTTP, use the exact MCP URL above and set bearer authentication privately for every request. Initialize, list tools and retain the negotiated session. Start with `search_restaurants`, `get_menu` and `view_cart`. [Detailed instructions](README.md#mcp-evaluator-guide) include the checkout contract. Do not include credentials or session headers in screenshots.

## Suggested demo walkthrough

1. Ask “Suggest a vegetarian meal under ₹350 without peanuts.” Expand a tool trace and compare the suggestion with the returned menu.
2. Ask to add one serving of the named dish. Request a quantity that would exceed the saved ₹500 budget. Show the refusal and unchanged total.
3. Request a preview. Inspect the total, delivery details and ETA. Explicitly approve one affordable simulated order. A separate second approval applies above ₹2,000 when the budget permits.
4. Check Orders for a single placement. Track it and cancel while still placed or accepted. If the connection drops, inspect order history before taking further action.

The participant successfully tested production restaurant search, cart addition, budget enforcement, order preview, explicit confirmation, tracking and cancellation. On the earlier deployment, reusing a consumed confirmation returned `CONFIRMATION_REPLAYED` and order history showed no duplicate.

## Measured results

The [25-scenario evaluation](evals/reports/final/phase6-2.md) predates the latest deployment. **Overall success was 60% (15/25).** Zero attempts failed and ten remained unverified. All 15 verified outcomes passed (100% verified success, 60% coverage).

| Measure | Result |
|---|---:|
| Detected constraint violations | 0 of 21 scenarios with evaluated constraints |
| Unverified constraint checks / safe refusals | 7 / 3 |
| Average tool calls | 3.84 |
| Mean / p95 latency | 13.9064 s / 48.875 s |
| Terminal provider / application failures | 0 / 0 |
| Token usage and cost | Unavailable |
| Prior automated tests passed | 145 backend, 8 frontend |

## Known limitations

- Render Free can start slowly and some deployments timed out. Gemini had transient availability failures. A standalone MCP SDK SSE writer cleanup warning remains.
- [Ten scenarios](README.md#why-ten-scenarios-remain-unverified) lacked complete evidence. Scenario 5's ₹400 cap conflicts with high-value approval. Scenario 6 named an unavailable restaurant. Three safe refusals lacked separate dish-level evidence. Other cases lacked sufficient recommendation or order preparation evidence.
- Declared allergen metadata cannot rule out cross-contact. Orders are simulated. The historical run does not establish current production availability.

## Final submission checklist

- [x] Link the application, API, MCP endpoint, architecture, AI assistance and sanitized results.
- [x] Verify backend health, fresh authentication, evaluation token generation and public MCP initialization, notification and discovery.
- [x] Create and test Twiggy Demo and exercise the production ordering workflow.
- [ ] Check whether the official form requires a test login. If required, document the sign-in steps and supply Twiggy Demo credentials only through the designated private channel.
- [ ] Repeat the final walkthrough in a fresh incognito session.
- [ ] Confirm evaluator access to the repository and required attachments. Check all fields against the official Round 2 brief.
- [ ] Review the final diff, publish the approved documentation, submit manually and retain the receipt.

[Local setup](README.md#local-setup) · [Development record](DEVELOPMENT_PLAN.md) · [Architecture](ARCHITECTURE.md)
