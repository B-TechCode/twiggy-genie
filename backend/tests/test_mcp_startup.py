"""Fresh interpreter per lifespan: the MCP session manager can only run once."""

import asyncio
import os
from pathlib import Path
import secrets
import subprocess
import sys

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
LOCAL = "http://127.0.0.1:10000/mcp"
PUBLIC = "https://twiggy-genie-api-sby4.onrender.com/mcp"


@pytest.mark.parametrize("url,in_process", [(LOCAL, True), (LOCAL, False), (PUBLIC, False)])
def test_production_startup_without_network(tmp_path, url, in_process):
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if k in os.environ}
    env.update(
        APP_ENV="production", PORT="10000", JWT_SECRET_KEY=secrets.token_hex(32),
        DATABASE_URL=f"sqlite:///{(tmp_path / 'startup.db').as_posix()}",
        MCP_SERVER_URL=url, MCP_IN_PROCESS=str(in_process),
    )
    subprocess.run(
        [sys.executable, str(Path(__file__).resolve())],
        env=env, cwd=tmp_path, check=True, timeout=60,
    )


@pytest.mark.parametrize("url", [PUBLIC, "http://localhost.invalid:10000/mcp",
                                  "http://localhost:0/mcp", LOCAL + "/"])
def test_in_process_rejects_remote_or_invalid_endpoint(url):
    from app.config import Settings

    with pytest.raises(ValueError):
        Settings(_env_file=None, mcp_server_url=url, mcp_in_process=True)


async def _check_startup():
    from unittest.mock import AsyncMock, MagicMock

    attempts = []

    def deny_network(event, args):
        if event in {"socket.getaddrinfo", "socket.connect"}:
            attempts.append(event)
            raise AssertionError("Unexpected outbound connection")

    sys.addaudithook(deny_network)
    import httpx
    from app.main import app, settings
    from app.agent import runtime
    from app.agent.cart_adapter import AuthenticatedCartAdapter
    from app.agent.internal_http import transport_options
    from app.agent.mcp_client import AuthenticatedMCPClient, MANDATORY_TOOLS
    from app.database import Base, engine
    from app.mcp import mcp_http_app

    assert settings.mcp_server_url == os.environ["MCP_SERVER_URL"]
    assert settings.mcp_in_process == (os.environ["MCP_IN_PROCESS"] == "True")
    assert "langgraph.graph" not in sys.modules
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:10000",
        ) as api:
            assert (await api.get("/api/health")).status_code == 200
            if settings.mcp_in_process:
                Base.metadata.create_all(engine)
                issued = await api.post("/api/eval/token", json={"diet": "veg", "city": "Pune"})
                token = issued.json()["token"]
                api.headers["Authorization"] = f"Bearer {token}"
                other = await api.post("/api/eval/token", json={"diet": "veg", "city": "Pune"})
                async with AuthenticatedMCPClient(LOCAL, token, 5, in_process=True) as client:
                    session_id, = mcp_http_app.session_users
                    rejected = await api.delete("/mcp", headers={
                        "Mcp-Session-Id": session_id,
                        "Authorization": "Bearer " + other.json()["token"],
                    })
                    assert rejected.status_code == 403
                    assert set(client._tools) == MANDATORY_TOOLS
                    assert (await client.call_tool("view_cart", {}))["items"] == []
                    assert (await client.call_tool("search_restaurants", {"city": "Pune"}))["total"] == 0
                assert client._delete_response_received
                assert not mcp_http_app.session_users
                assert (await api.post("/mcp", headers={"Authorization": "Bearer invalid"})).status_code == 401
                # A nonexistent item must reach the authenticated REST route, without TCP.
                from app.agent.errors import GenieError
                adapter = AuthenticatedCartAdapter(LOCAL, token, 5, in_process=True)
                with pytest.raises(GenieError) as missing:
                    await adapter.remove_item("missing")
                assert missing.value.status_code == 404
                model = MagicMock()
                model.ainvoke = AsyncMock(side_effect=AssertionError("Unexpected provider call"))
                runtime._model = lambda settings: model
                created = await api.post("/api/chat/conversations", json={"title": "Offline"})
                response = await api.post(
                    f"/api/chat/conversations/{created.json()['id']}/messages",
                    json={"content": "make it two"},
                )
                events = [line[7:] for line in response.text.splitlines() if line.startswith("event: ")]
                assert events == ["message_start", "tool_call_started", "tool_call_completed",
                                  "clarification_required", "message_delta", "done"]
                model.ainvoke.assert_not_awaited()
            else:
                assert not transport_options(settings.mcp_server_url, False)
                adapter = AuthenticatedCartAdapter(settings.mcp_server_url, "unused", 1)
                assert adapter._trust_env == (settings.mcp_server_url == PUBLIC)
                assert adapter._api_root == settings.mcp_server_url.removesuffix("/mcp") + "/api"
    assert attempts == []


if __name__ == "__main__":
    asyncio.run(_check_startup())
