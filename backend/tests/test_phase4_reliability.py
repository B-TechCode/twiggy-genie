from __future__ import annotations

import asyncio
import sys
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from mcp.types import Tool
from mcp.server.fastmcp import FastMCP
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agent import mcp_client as mcp_module
from app.agent.errors import GenieError
from app.agent.graph import build_genie_graph
from app.agent.llm_reliability import invoke_with_retries
from app.agent.mcp_client import AuthenticatedMCPClient
from app.agent.restrictions import (
    apply_session_restrictions,
    extract_session_restrictions,
)
from app.agent import runtime as runtime_module
from app.agent.runtime import AgentRuntime
from app.config import Settings
from app.database import Base, get_db
from app.api.chat import (
    ChatAuth,
    get_agent_runtime,
    get_chat_auth,
    router as chat_router,
)
from app.models import Cart, ChatMessage, Conversation, User, UserProfile


@pytest.fixture
def chat_app(tmp_path):
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'phase4_reliability.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    test_app = FastAPI()
    test_app.include_router(chat_router)
    test_app.dependency_overrides[get_db] = override_db
    test_app.state.test_session_factory = SessionFactory
    with SessionFactory() as db:
        user = User(email="reliability-user@twiggy.local", password_hash="unused")
        user.profile = UserProfile(
            name="Reliability",
            delivery_address="Bengaluru",
            city="Bengaluru",
            diet="veg",
            allergens=[],
            default_budget=Decimal("500"),
        )
        user.cart = Cart(version=1)
        db.add(user)
        db.commit()
        user_id = user.id

    with SessionFactory() as db:
        user = db.get(User, user_id)
        test_app.dependency_overrides[get_chat_auth] = lambda: ChatAuth(
            user=user,
            bearer_token="test-token",
        )
        with TestClient(test_app) as client:
            yield client, user_id
    test_app.dependency_overrides.clear()
    engine.dispose()


class ProviderError(Exception):
    def __init__(self, status_code, headers=None):
        super().__init__("sensitive provider detail")
        self.code = status_code
        self.response = type(
            "Response",
            (),
            {"status_code": status_code, "headers": headers or {}},
        )()


async def no_sleep(delay: float) -> None:
    return None


def _retry(
    operation,
    *,
    retries=2,
    base_delay=0,
    max_delay=1,
    deadline=None,
    sleep=no_sleep,
):
    async def run():
        return await invoke_with_retries(
            operation,
            retry_limit=retries,
            base_delay=base_delay,
            max_delay=max_delay,
            attempt_timeout=1,
            deadline=deadline or asyncio.get_running_loop().time() + 5,
            correlation_id="correlation-test",
            sleep=sleep,
            uniform=lambda low, high: high,
        )

    return run()


def test_gemini_503_retries_once_and_succeeds():
    attempts = 0

    async def request():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ProviderError(503)
        return "ok"

    assert asyncio.run(_retry(request)) == "ok"
    assert attempts == 2


def test_gemini_retry_exhaustion_returns_sanitized_provider_error():
    attempts = 0

    async def request():
        nonlocal attempts
        attempts += 1
        raise ProviderError(503)

    with pytest.raises(GenieError) as error:
        asyncio.run(_retry(request, retries=2))
    assert attempts == 3
    assert error.value.code == "MODEL_PROVIDER_UNAVAILABLE"
    assert "sensitive" not in error.value.message


def test_gemini_429_respects_retry_after():
    attempts = 0
    delays = []

    async def record_sleep(delay: float) -> None:
        delays.append(delay)

    async def request():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ProviderError(429, {"Retry-After": "0.25"})
        return "ok"

    result = asyncio.run(
        _retry(
            request,
            retries=1,
            base_delay=0.01,
            max_delay=0.1,
            sleep=record_sleep,
        )
    )
    assert result == "ok"
    assert attempts == 2
    assert delays == [0.25]


def test_gemini_permanent_error_is_not_retried():
    attempts = 0

    async def request():
        nonlocal attempts
        attempts += 1
        raise ProviderError(401)

    with pytest.raises(GenieError) as error:
        asyncio.run(_retry(request, retries=4))
    assert attempts == 1
    assert error.value.code == "MODEL_AUTH_FAILED"


def test_gemini_attempt_timeout_retries_but_deadline_stops_attempts():
    attempts = 0

    async def check_timeouts():
        nonlocal attempts
        async def timeout_request():
            nonlocal attempts
            attempts += 1
            await asyncio.sleep(0.05)

        with pytest.raises(GenieError) as error:
            await invoke_with_retries(
                timeout_request,
                retry_limit=2,
                base_delay=0,
                max_delay=0.1,
                attempt_timeout=0.005,
                deadline=asyncio.get_running_loop().time() + 1,
                correlation_id="timeout-test",
                sleep=no_sleep,
            )
        assert attempts == 3
        assert error.value.code == "MODEL_TIMEOUT"

        async def already_expired():
            return "should not execute"

        with pytest.raises(GenieError) as expired:
            await invoke_with_retries(
                already_expired,
                retry_limit=2,
                base_delay=0,
                max_delay=0.1,
                attempt_timeout=1,
                deadline=asyncio.get_running_loop().time() - 1,
                correlation_id="deadline-test",
                sleep=no_sleep,
            )
        assert expired.value.code == "MODEL_TIMEOUT"

    asyncio.run(check_timeouts())


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I am allergic to peanuts", ["peanut"]),
        ("I am allergic to tree nuts", ["tree_nut"]),
        ("I am allergic to peanuts and tree nuts", ["peanut", "tree_nut"]),
    ],
)
def test_peanut_and_tree_nut_restrictions_are_distinct(text, expected):
    parsed = extract_session_restrictions(text, {})
    assert parsed["allergens"] == expected
    request = apply_session_restrictions(
        "search_restaurants",
        {"city": "Bengaluru", "allergens": []},
        profile={"diet": "veg", "allergens": [], "default_budget": None},
        session=parsed,
    )
    assert request["allergens"] == expected


class FakeGemini:
    def __init__(self):
        self.responses = [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "search_restaurants",
                        "args": {"city": "Bengaluru", "diet": "veg", "budget": 500},
                        "id": "search-once",
                    }
                ],
            ),
            ProviderError(503),
            AIMessage(content="I found verified restaurants under ₹500."),
        ]
        self.calls = 0
        self.bound_tools = None

    def bind_tools(self, tools):
        self.bound_tools = tools
        return self

    async def ainvoke(self, messages):
        self.calls += 1
        value = self.responses.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


class FakeCommerceMCP:
    model_tool_schemas = [
        {
            "name": "search_restaurants",
            "description": "Search restaurants.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string"},
                    "diet": {"type": "string"},
                    "budget": {"type": "number"},
                },
                "required": ["city"],
                "additionalProperties": False,
            },
        }
    ]

    def __init__(self):
        self.calls = []

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return {
            "items": [
                {"id": "R001", "name": "Verified Restaurant", "city": "Bengaluru"}
            ],
            "total": 1,
        }


class NoopCartAdapter:
    pass


async def noop_emit(event):
    return None


async def noop_preview(preview, cart):
    return preview


async def noop_tool_result(name, call_id, result):
    return None


def test_graph_continues_after_llm_retry_without_repeating_mcp_operation():
    model = FakeGemini()
    mcp = FakeCommerceMCP()
    run = build_genie_graph(
        model=model,
        mcp_client=mcp,
        cart_adapter=NoopCartAdapter(),
        profile={"diet": "veg", "allergens": ["peanut"], "default_budget": "500"},
        session_restrictions={"diet": "veg", "allergens": ["peanut"], "budget": "500"},
        conversation_state={},
        user_message="Find vegetarian food under 500 rupees in Bengaluru. I am allergic to peanuts.",
        history=[],
        request_timeout=1,
        total_timeout=5,
        llm_max_retries=1,
        retry_base_delay=0,
        retry_max_delay=0.1,
        correlation_id="graph-retry-test",
        max_iterations=4,
        max_tool_calls=4,
        emit=noop_emit,
        on_preview=noop_preview,
        on_tool_result=noop_tool_result,
    )
    result = asyncio.run(run())
    assert "verified restaurants" in result["response"]
    assert model.calls == 3
    assert [name for name, _ in mcp.calls] == ["search_restaurants"]
    assert model.bound_tools is not None
    assert all(
        "additionalProperties" not in tool["parameters"]
        for tool in model.bound_tools
    )
    # The original schema remains authoritative at validation/execution time.
    assert mcp.model_tool_schemas[0]["parameters"]["additionalProperties"] is False


def _local_mcp_server(*, add_to_cart, search_restaurants):
    server = FastMCP(
        name="Local lifecycle test MCP",
        streamable_http_path="/mcp",
        json_response=True,
        stateless_http=False,
    )

    async def get_menu(restaurant_id: str) -> dict:
        return {"restaurant_id": restaurant_id, "items": []}

    async def view_cart() -> dict:
        return {"items": [], "total": "0.00", "version": 1}

    async def preview_order() -> dict:
        return {"items": [], "total": "0.00"}

    async def place_order(confirmation_id: str) -> dict:
        return {"id": 1, "status": "PLACED"}

    async def track_order(order_id: int) -> dict:
        return {"id": order_id, "status": "PLACED"}

    async def cancel_order(order_id: int) -> dict:
        return {"id": order_id, "status": "CANCELLED"}

    tools = {
        "search_restaurants": search_restaurants,
        "get_menu": get_menu,
        "add_to_cart": add_to_cart,
        "view_cart": view_cart,
        "preview_order": preview_order,
        "place_order": place_order,
        "track_order": track_order,
        "cancel_order": cancel_order,
    }
    for name, function in tools.items():
        server.tool(name=name)(function)

    return server


def _recording_asgi_app(app, deletes):
    class RecordingApp:
        async def __call__(self, scope, receive, send):
            if scope["type"] == "http" and scope["method"] == "DELETE":
                deletes.append(scope["path"])
            await app(scope, receive, send)

    return RecordingApp()


@pytest.mark.parametrize("failure", ["provider", "timeout"])
def test_real_mcp_session_closes_after_provider_failure_or_timeout(
    monkeypatch,
    failure,
):
    deletes = []

    async def search_restaurants(city: str) -> dict:
        return {"items": [], "total": 0}

    async def add_to_cart(dish_id: str, quantity: int = 1) -> dict:
        return {"dish_id": dish_id, "quantity": quantity}

    local_server = _local_mcp_server(
        add_to_cart=add_to_cart,
        search_restaurants=search_restaurants,
    )
    mcp_app = _recording_asgi_app(local_server.streamable_http_app(), deletes)
    original_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        mcp_module.httpx,
        "AsyncClient",
        lambda *args, **kwargs: original_async_client(
            *args,
            transport=httpx.ASGITransport(app=mcp_app),
            **kwargs,
        ),
    )

    async def run_failure():
        async with local_server.session_manager.run():
            with pytest.raises(GenieError):
                async with AuthenticatedMCPClient(
                    "http://127.0.0.1:8000/mcp",
                    "local-test-token",
                    2,
                    correlation_id=f"mcp-{failure}-test",
                ):
                    if failure == "provider":
                        async def provider_failure():
                            raise ProviderError(503)

                        await invoke_with_retries(
                            provider_failure,
                            retry_limit=0,
                            base_delay=0,
                            max_delay=0,
                            attempt_timeout=1,
                            deadline=asyncio.get_running_loop().time() + 1,
                            correlation_id=f"mcp-{failure}-test",
                        )
                    else:
                        async def provider_timeout():
                            await asyncio.sleep(30)

                        await invoke_with_retries(
                            provider_timeout,
                            retry_limit=0,
                            base_delay=0,
                            max_delay=0,
                            attempt_timeout=0.01,
                            deadline=asyncio.get_running_loop().time() + 1,
                            correlation_id=f"mcp-{failure}-test",
                        )

    asyncio.run(asyncio.wait_for(run_failure(), timeout=7))
    assert len(deletes) == 1 and deletes[0].endswith("/mcp")


class _SearchGemini:
    def __init__(self, *, add_to_cart=False):
        self.add_to_cart = add_to_cart
        self.calls = 0

    def bind_tools(self, tools):
        self.tools = tools
        return self

    async def ainvoke(self, messages):
        self.calls += 1
        if self.calls == 1:
            if self.add_to_cart:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "add_to_cart",
                            "id": "add-once",
                            "args": {"dish_id": "DTEST1", "quantity": 1},
                        }
                    ],
                )
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "search_restaurants",
                        "id": "search-once",
                        "args": {
                            "city": "Bengaluru",
                            "diet": "veg",
                            "allergens": ["peanut"],
                        },
                    }
                ],
            )
        return AIMessage(
            content=(
                "I found verified options. This may be peanut-safe. "
                "Allergen details are incomplete."
            )
        )


def test_chat_sse_completes_with_real_local_mcp_http_transport(
    chat_app,
    monkeypatch,
):
    _, user_id = chat_app
    session_factory = chat_app[0].app.state.test_session_factory
    with session_factory() as db:
        user = db.get(User, user_id)
        user.profile.allergens = ["peanut"]
        conversation_id = "44444444-4444-4444-8444-444444444444"
        conversation = Conversation(
            id=conversation_id,
            user_id=user_id,
            state={"session_restrictions": {}, "verified_dishes": {}, "verified_restaurants": {}},
        )
        db.add(conversation)
        db.commit()

    mcp_calls = []
    deletes = []

    async def search_restaurants(
        city: str,
        diet: str | None = None,
        allergens: list[str] | None = None,
    ) -> dict:
        mcp_calls.append((city, diet, allergens))
        return {
            "items": [
                {"id": "R001", "name": "Verified Restaurant", "city": city}
            ],
            "total": 18,
        }

    async def add_to_cart(dish_id: str, quantity: int = 1) -> dict:
        return {"dish_id": dish_id, "quantity": quantity}

    local_server = _local_mcp_server(
        add_to_cart=add_to_cart,
        search_restaurants=search_restaurants,
    )
    mcp_app = _recording_asgi_app(local_server.streamable_http_app(), deletes)
    original_async_client = httpx.AsyncClient

    def local_async_client(*args, **kwargs):
        kwargs["transport"] = httpx.ASGITransport(app=mcp_app)
        return original_async_client(*args, **kwargs)

    monkeypatch.setattr(mcp_module.httpx, "AsyncClient", local_async_client)
    monkeypatch.setattr(runtime_module, "SessionLocal", session_factory)
    model = _SearchGemini()
    runtime = AgentRuntime(
        model_override=model,
        settings_override=Settings(
            _env_file=None,
            mcp_server_url="http://127.0.0.1:8000/mcp",
            agent_request_timeout=2,
            agent_total_timeout=5,
            agent_llm_max_retries=0,
        ),
    )

    test_app = FastAPI()
    test_app.include_router(chat_router)
    test_app.mount("/", mcp_app)

    def override_db():
        with session_factory() as db:
            yield db

    test_app.dependency_overrides[get_db] = override_db
    test_app.dependency_overrides[get_chat_auth] = lambda: ChatAuth(
        user=User(id=user_id),
        bearer_token="local-test-token",
    )
    test_app.dependency_overrides[get_agent_runtime] = lambda: runtime
    async def consume_response():
        async with original_async_client(
            transport=httpx.ASGITransport(app=test_app),
            base_url="http://testserver",
            timeout=8,
        ) as client:
            async with client.stream(
                "POST",
                f"/api/chat/conversations/{conversation_id}/messages",
                json={
                    "content": (
                        "Find vegetarian restaurants in Bengaluru. "
                        "I am allergic to peanuts."
                    )
                },
            ) as response:
                body = ""
                async for chunk in response.aiter_text():
                    body += chunk
                return response.status_code, body

    async def run():
        async with local_server.session_manager.run():
            return await asyncio.wait_for(consume_response(), timeout=8)

    status_code, body = asyncio.run(run())
    event_names = [
        line.removeprefix("event: ").strip()
        for line in body.splitlines()
        if line.startswith("event: ")
    ]
    assert status_code == 200
    assert event_names.count("done") == 1
    assert event_names[-1] == "done"
    assert model.calls == 2
    assert mcp_calls == [("Bengaluru", "veg", ["peanut"])]
    assert len(deletes) == 1 and deletes[0].endswith("/mcp")
    assert body.count(
        "I use the catalogue's declared allergen data to filter for peanuts. "
        "Cross-contact information is unavailable."
    ) == 1
    assert "peanut-safe" not in body.lower()
    with session_factory() as db:
        messages = list(
            db.query(ChatMessage)
            .filter(ChatMessage.conversation_id == conversation_id)
            .all()
        )
        assert sum(message.role == "assistant" for message in messages) == 1
        assert sum(message.role == "tool" for message in messages) == 1


def test_closing_sse_consumer_cleans_mcp_after_single_mutation(
    chat_app,
    monkeypatch,
):
    _, user_id = chat_app
    session_factory = chat_app[0].app.state.test_session_factory
    conversation_id = "55555555-5555-4555-8555-555555555555"
    with session_factory() as db:
        db.add(
            Conversation(
                id=conversation_id,
                user_id=user_id,
                state={
                    "session_restrictions": {},
                    "verified_dishes": {"DTEST1": {"id": "DTEST1"}},
                    "verified_restaurants": {},
                },
            )
        )
        db.commit()

    deletes = []
    mutation_started = asyncio.Event()
    mutation_count = 0

    async def search_restaurants(
        city: str,
        diet: str | None = None,
        allergens: list[str] | None = None,
    ) -> dict:
        return {"items": [], "total": 0}

    async def add_to_cart(dish_id: str, quantity: int = 1) -> dict:
        nonlocal mutation_count
        mutation_count += 1
        mutation_started.set()
        await asyncio.sleep(30)
        return {"dish_id": dish_id, "quantity": quantity}

    local_server = _local_mcp_server(
        add_to_cart=add_to_cart,
        search_restaurants=search_restaurants,
    )
    mcp_app = _recording_asgi_app(local_server.streamable_http_app(), deletes)
    original_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        mcp_module.httpx,
        "AsyncClient",
        lambda *args, **kwargs: original_async_client(
            *args,
            transport=httpx.ASGITransport(app=mcp_app),
            **kwargs,
        ),
    )
    monkeypatch.setattr(runtime_module, "SessionLocal", session_factory)
    runtime = AgentRuntime(
        model_override=_SearchGemini(add_to_cart=True),
        settings_override=Settings(
            _env_file=None,
            mcp_server_url="http://127.0.0.1:8000/mcp",
            agent_request_timeout=2,
            agent_total_timeout=5,
            agent_llm_max_retries=0,
        ),
    )

    async def disconnect_during_tool():
        async with local_server.session_manager.run():
            events = runtime.stream_message(
                user_id=user_id,
                conversation_id=conversation_id,
                bearer_token="local-test-token",
                text="Add DTEST1 to my cart.",
                correlation_id="disconnect-lifecycle-test",
            )
            assert (await anext(events))["event"] == "message_start"
            while (await anext(events))["event"] != "tool_call_started":
                pass
            await asyncio.wait_for(mutation_started.wait(), timeout=3)
            await asyncio.wait_for(events.aclose(), timeout=7)

    asyncio.run(disconnect_during_tool())
    assert mutation_count == 1
    assert len(deletes) == 1 and deletes[0].endswith("/mcp")
    with session_factory() as db:
        messages = list(
            db.query(ChatMessage)
            .filter(ChatMessage.conversation_id == conversation_id)
            .all()
        )
        assert sum(message.role == "assistant" for message in messages) == 0


def test_mcp_contexts_close_in_reverse_entry_order(monkeypatch):
    closed = []

    class FakeHttpClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            closed.append("http")

    @asynccontextmanager
    async def fake_transport(url, *, http_client, terminate_on_close):
        assert terminate_on_close is True
        yield object(), object(), lambda: None
        closed.append("transport")

    class FakeSession:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            closed.append("session")

        async def initialize(self):
            return None

        async def list_tools(self, cursor=None):
            return type(
                "ToolPage",
                (),
                {
                    "tools": [
                        Tool(
                            name=name,
                            inputSchema={"type": "object", "properties": {}},
                        )
                        for name in mcp_module.MANDATORY_TOOLS
                    ],
                    "nextCursor": None,
                },
            )()

    monkeypatch.setattr(mcp_module.httpx, "AsyncClient", FakeHttpClient)
    monkeypatch.setattr(mcp_module, "streamable_http_client", fake_transport)
    monkeypatch.setattr(mcp_module, "ClientSession", FakeSession)

    async def lifecycle():
        async with AuthenticatedMCPClient(
            "http://localhost:8000/mcp",
            "test-bearer",
            1,
        ):
            assert len(closed) == 0

    asyncio.run(lifecycle())
    assert closed == ["session", "transport", "http"]


def test_mcp_cleanup_timeout_is_bounded_and_reported(caplog):
    class SlowStack:
        async def aclose(self):
            await asyncio.sleep(30)

    client = AuthenticatedMCPClient(
        "http://127.0.0.1:8000/mcp",
        "local-test-token",
        0.05,
        correlation_id="cleanup-timeout-test",
    )
    client._stack = SlowStack()

    async def close():
        started = asyncio.get_running_loop().time()
        with pytest.raises(GenieError) as error:
            await client._close_stack()
        elapsed = asyncio.get_running_loop().time() - started
        return error.value, elapsed

    error, elapsed = asyncio.run(close())
    assert error.code == "MCP_CLEANUP_TIMEOUT"
    assert elapsed < 1
    assert client._stack is None
    assert "MCP cleanup exceeded its deadline" in caplog.text


@pytest.mark.parametrize(
    ("error_code", "status_code"),
    [
        ("MODEL_PROVIDER_UNAVAILABLE", 503),
        ("MODEL_TIMEOUT", 504),
    ],
)
def test_runtime_sse_error_is_sanitized_and_correlated(
    monkeypatch,
    error_code,
    status_code,
):
    user_id = 14
    settings = Settings(_env_file=None, agent_enabled=False)
    runtime = AgentRuntime(model_override=object(), settings_override=settings)
    conversation_id = "33333333-3333-4333-8333-333333333333"

    class FakeMCPClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return None

    def failing_graph(**kwargs):
        async def run():
            raise GenieError(
                error_code,
                "Gemini request failed safely.",
                status_code,
            )

        return run

    monkeypatch.setattr(
        runtime,
        "_load_and_lock",
        lambda **kwargs: {
            "profile": {},
            "session_restrictions": {},
            "conversation_state": {},
            "history": [],
            "user_text": "find food",
        },
    )
    monkeypatch.setattr(runtime, "_release_lock", lambda **kwargs: None)
    monkeypatch.setattr(runtime_module, "AuthenticatedMCPClient", FakeMCPClient)
    monkeypatch.setattr(runtime_module, "build_genie_graph", failing_graph)

    async def collect():
        return [
            event
            async for event in runtime.stream_message(
                user_id=user_id,
                conversation_id=conversation_id,
                bearer_token="never-log-this",
                text="find food",
                correlation_id="correlation-safe-test",
            )
        ]

    events = asyncio.run(collect())
    error = next(event for event in events if event["event"] == "error")
    assert error["data"]["code"] == error_code
    assert error["data"]["correlation_id"] == "correlation-safe-test"
    assert "never-log-this" not in str(events)
    assert "sensitive provider detail" not in str(events)
    assert [event["event"] for event in events].count("done") == 1


def test_chat_endpoint_emits_only_one_terminal_done(chat_app):
    client, user_id = chat_app
    from app.auth.security import create_access_token

    token = create_access_token(str(user_id))
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/chat/conversations",
        headers=headers,
        json={"title": "terminal event"},
    )
    conversation_id = created.json()["id"]

    class DuplicateDoneRuntime:
        async def stream_message(self, **kwargs):
            yield {
                "event": "done",
                "data": {
                    "correlation_id": kwargs["correlation_id"],
                    "status": "completed",
                },
            }
            yield {
                "event": "done",
                "data": {
                    "correlation_id": kwargs["correlation_id"],
                    "status": "completed",
                },
            }

    client.app.dependency_overrides[get_agent_runtime] = (
        lambda: DuplicateDoneRuntime()
    )
    response = client.post(
        f"/api/chat/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "hello"},
    )
    assert response.status_code == 200
    assert response.text.count("event: done") == 1


def test_chat_conversation_timestamps_are_explicit_utc(chat_app):
    client, user_id = chat_app
    from app.auth.security import create_access_token

    token = create_access_token(str(user_id))
    response = client.post(
        "/api/chat/conversations",
        headers={"Authorization": f"Bearer {token}"},
        json={"title": "UTC"},
    )
    assert response.status_code == 201
    assert response.json()["created_at"].endswith("+00:00")
    assert response.json()["updated_at"].endswith("+00:00")

    conversation_id = response.json()["id"]
    detail = client.get(
        f"/api/chat/conversations/{conversation_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert detail.status_code == 200
    assert detail.json()["messages"] == []


@pytest.mark.parametrize("cancel", [False, True])
def test_mcp_primary_failure_survives_nested_cleanup(monkeypatch, caplog, cancel):
    closed = []
    primary = httpx.ConnectError("private-connection-text")

    @asynccontextmanager
    async def transport(url, *, http_client, terminate_on_close):
        owner = asyncio.current_task()
        try:
            yield object(), object(), lambda: None
        finally:
            closed.append(asyncio.current_task() is owner)
            request = httpx.Request("POST", "https://private.invalid/mcp")
            status = httpx.HTTPStatusError(
                "private-status-text", request=request,
                response=httpx.Response(421, request=request),
            )
            raise ExceptionGroup("private-group-text", [ExceptionGroup("nested", [status])])

    class Session:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def initialize(self):
            if cancel:
                owner.cancel()
                await asyncio.sleep(0)
            raise primary

    monkeypatch.setattr(mcp_module, "streamable_http_client", transport)
    monkeypatch.setattr(mcp_module, "ClientSession", Session)

    async def run():
        nonlocal owner
        owner = asyncio.current_task()
        async with AuthenticatedMCPClient("http://localhost:10000/mcp", "private-bearer", 1):
            pytest.fail("Unexpected initialized session")

    owner = None
    if cancel:
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(run())
    else:
        with pytest.raises(GenieError) as failure:
            asyncio.run(run())
        assert failure.value.__cause__ is primary
        assert "stage=initialize" in caplog.text and "ConnectError" in caplog.text
    assert closed == [True]
    assert "HTTPStatusError(status=421)" in caplog.text
    assert "private-" not in caplog.text and "private.invalid" not in caplog.text
