from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

from langchain_core.messages import AIMessage, HumanMessage

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent.graph import build_genie_graph
from app.agent.restrictions import (
    clarification_for,
    extract_session_restrictions,
    mutation_is_explicit,
)


def test_session_allergen_extraction_supports_food_aliases_and_suffixes():
    previous = {"allergens": ["peanut"]}
    restrictions = extract_session_restrictions(
        "I have an egg allergy, avoid soy, shellfish and gluten free food",
        previous,
    )
    assert restrictions["allergens"] == [
        "egg",
        "gluten",
        "peanut",
        "shellfish",
        "soy",
    ]

    prawn = extract_session_restrictions("I have a prawn allergy", {})
    assert prawn["allergens"] == ["shellfish"]


def test_clarification_detects_vague_food_requests_and_missing_quantity_targets():
    assert clarification_for("Find me something nice", {}) is not None
    assert clarification_for("get me a light jain lunch", {}) is None
    assert clarification_for("make it two", {}, cart={"items": []}) is not None
    assert clarification_for(
        "make it two",
        {},
        cart={
            "items": [
                {"dish_id": "D1", "name": "Masala Dosa"},
            ]
        },
    ) is None


def test_quantity_request_uses_conversation_context_to_select_cart_item():
    cart = {
        "items": [
            {"dish_id": "D1", "name": "Masala Dosa"},
            {"dish_id": "D2", "name": "Idli"},
        ]
    }
    assert clarification_for("make it two", {}, cart=cart) is not None
    assert clarification_for(
        "make it two",
        {},
        history=[HumanMessage(content="Please add Masala Dosa.")],
        cart=cart,
    ) is None


def test_clear_order_request_allows_cart_preparation_not_order_placement():
    assert mutation_is_explicit("add_to_cart", "Order chicken biryani for two.")
    assert mutation_is_explicit("preview_order", "Order chicken biryani for two.")


def test_quantity_without_cart_target_returns_clarification_without_model_call():
    class Model:
        calls = 0

        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages):
            self.calls += 1
            raise AssertionError("Ambiguous quantity must not invoke Gemini.")

    class MCP:
        model_tool_schemas = []

        async def call_tool(self, name, arguments):
            assert name == "view_cart"
            return {"items": [], "total": "0"}

    async def emit(event):
        events.append(event)

    async def no_preview(preview, cart):
        return preview

    async def no_tool_result(name, call_id, data):
        return None

    events = []
    model = Model()
    run = build_genie_graph(
        model=model,
        mcp_client=MCP(),
        cart_adapter=object(),
        profile={"diet": "veg", "allergens": [], "default_budget": None},
        session_restrictions={"allergens": []},
        conversation_state={},
        user_message="make it two",
        history=[],
        request_timeout=1,
        total_timeout=5,
        llm_max_retries=0,
        retry_base_delay=0,
        retry_max_delay=0,
        correlation_id="quantity-clarification",
        max_iterations=4,
        max_tool_calls=8,
        emit=emit,
        on_preview=no_preview,
        on_tool_result=no_tool_result,
    )
    result = asyncio.run(run())
    assert model.calls == 0
    assert result["clarification_required"] is True
    assert "which item" in result["response"].lower()
    assert [(event["event"], event["data"]["tool"]) for event in events] == [
        ("tool_call_started", "view_cart"), ("tool_call_completed", "view_cart"),
    ]


@pytest.mark.parametrize("mode", ["menu", "empty_cuisine", "unauthorized_add"])
def test_recommendation_search_routes_to_restricted_verified_menus(mode):
    search = {"city": "Pune"}
    if mode == "empty_cuisine":
        search["cuisine"] = "Chinese"
    class Model:
        def __init__(self):
            self.responses = iter(
                [
                    AIMessage(
                        content="",
                        tool_calls=[
                            {
                                "name": "search_restaurants",
                                "id": "search",
                                "args": search,
                            }
                        ],
                    ),
                    AIMessage(content="", tool_calls=[{
                        "id": "add", "name": "add_to_cart", "args": {"dish_id": "D1", "quantity": 2},
                    }]) if mode == "unauthorized_add" else
                    AIMessage(content="A Jain-friendly meal is available."),
                ]
            )
            self.messages = []

        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages):
            self.messages.append(messages)
            return next(self.responses)

    class MCP:
        model_tool_schemas = [
            {"name": "add_to_cart", "parameters": {"type": "object"}},
            {
                "name": "search_restaurants",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "city": {"type": "string"},
                        "diet": {"type": "string"},
                        "allergens": {"type": "array", "items": {"type": "string"}},
                        "budget": {"type": ["number", "string", "null"]},
                    },
                    "required": ["city"],
                },
            },
            {
                "name": "get_menu",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "restaurant_id": {"type": "string"},
                        "diet": {"type": "string"},
                        "allergens": {"type": "array", "items": {"type": "string"}},
                        "budget": {"type": ["number", "string", "null"]},
                    },
                    "required": ["restaurant_id"],
                },
            },
        ]

        def __init__(self):
            self.calls = []

        async def call_tool(self, name, arguments):
            self.calls.append((name, arguments))
            if name == "search_restaurants":
                if arguments.get("cuisine"):
                    return {"total": 0, "items": []}
                return {
                    "items": [
                        {"id": "R1", "name": "Verified Restaurant", "city": "Pune"}
                    ]
                }
            assert name == "get_menu"
            return {
                "restaurant_id": "R1",
                "items": [
                    {
                        "id": "D1",
                        "name": "Jain Khichdi",
                        "price": "200",
                        "veg_type": "veg",
                        "jain_friendly": True,
                        "allergens": [],
                    }
                ],
            }

    async def emit(event):
        events.append(event)

    async def no_preview(preview, cart):
        return preview

    async def no_tool_result(name, call_id, data):
        return None

    events = []
    model = Model()
    mcp = MCP()
    run = build_genie_graph(
        model=model,
        mcp_client=mcp,
        cart_adapter=object(),
        profile={"diet": "jain", "allergens": ["soy"], "default_budget": "500"},
        session_restrictions={"diet": "jain", "allergens": ["soy"], "budget": "500"},
        conversation_state={},
        user_message={
            "unauthorized_add": "Jain meal for two", "empty_cuisine": "Chinese food, allergic to soy",
            "menu": "Get me a light Jain lunch.",
        }[mode],
        history=[],
        request_timeout=1,
        total_timeout=5,
        llm_max_retries=0,
        retry_base_delay=0,
        retry_max_delay=0,
        correlation_id="jain-menu-routing",
        max_iterations=4,
        max_tool_calls=8,
        emit=emit,
        on_preview=no_preview,
        on_tool_result=no_tool_result,
    )
    result = asyncio.run(run())

    if mode == "empty_cuisine":
        assert [name for name, _ in mcp.calls] == ["search_restaurants", "search_restaurants", "get_menu"]
        assert mcp.calls[1][1] == {"city": "Pune", "page": 1, "allergens": ["soy"], "diet": "jain", "budget": 500}
    else:
        assert [name for name, _ in mcp.calls] == ["search_restaurants", "get_menu"]
    menu_args = mcp.calls[-1][1]
    assert menu_args["restaurant_id"] == "R1"
    assert menu_args["diet"] == "jain"
    assert menu_args["allergens"] == ["soy"]
    assert menu_args["budget"] == 500
    assert any(event["event"] == "tool_call_completed" and event["data"]["tool"] == "get_menu" for event in events)
    assert "restaurant search results alone are not a completed recommendation" in model.messages[0][0].content.lower()
    if mode == "unauthorized_add":
        assert "Jain Khichdi" in result["response"] and "haven't changed" in result["response"]
        assert events[-1]["data"]["error"]["code"] == "USER_ACTION_REQUIRED"
    else:
        assert "jain-friendly meal is available" in result["response"].lower()
    assert "Jain Khichdi" in model.messages[1][0].content
    assert [m.tool_call_id for m in model.messages[1] if hasattr(m, "tool_call_id")] == ["search"]


def test_unrelated_order_and_quantity_mentions_do_not_authorize_changes():
    for text in ("track my order", "do not order", "order status"):
        assert not mutation_is_explicit("add_to_cart", text)
        assert not mutation_is_explicit("preview_order", text)
    assert not mutation_is_explicit("update_cart_item", "make it Jain")
    assert extract_session_restrictions("avoid eggplant", {})["allergens"] == []
    assert extract_session_restrictions("soy or tofu? Actually avoid soy", {})["allergens"] == ["soy"]


def test_quantity_update_and_direct_ingredient_conflicts():
    from unittest.mock import AsyncMock, Mock
    from app.guardrails.safety import normalize_allergens

    model = Mock()
    model.bind_tools.return_value = model
    model.ainvoke = AsyncMock(side_effect=[
        AIMessage(content="", tool_calls=[{"id": "q", "name": "update_cart_item",
                                           "args": {"dish_id": "D1", "quantity": 2}}]),
        AIMessage(content="Quantity updated."),
    ])
    cart = {"items": [{"dish_id": "D1", "name": "Idli", "quantity": 1}]}
    mcp = Mock(model_tool_schemas=[], call_tool=AsyncMock(return_value=cart))
    adapter = Mock(update_quantity=AsyncMock(return_value={"items": []}))
    emit = AsyncMock()
    def run(text, allergens):
        return asyncio.run(build_genie_graph(
            model=model, mcp_client=mcp, cart_adapter=adapter,
            profile={"diet": "veg", "allergens": allergens, "default_budget": 500},
            session_restrictions={}, conversation_state={}, user_message=text,
            history=[], request_timeout=1, total_timeout=5, llm_max_retries=0,
            retry_base_delay=0, retry_max_delay=0, correlation_id="offline",
            max_iterations=4, max_tool_calls=8, emit=emit,
            on_preview=AsyncMock(), on_tool_result=AsyncMock(),
        )())

    for alias, allergen in [("eggs", "egg"), ("prawn", "shellfish"), ("soya", "soy"), ("wheat", "gluten")]:
        assert normalize_allergens([alias]) == [allergen]
        result = run(f"I want {alias} curry", [allergen])
        assert allergen in result["response"]
        assert emit.await_args.args[0]["event"] == "restriction_refusal"
    model.ainvoke.assert_not_awaited()
    run("make it two", ["soy"])
    adapter.update_quantity.assert_awaited_once_with("D1", 2, allergens=["soy"], budget="500")
