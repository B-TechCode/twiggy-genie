from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import AsyncExitStack
from datetime import timedelta
from typing import Any

import httpx
from jsonschema import ValidationError, validate
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import McpError
from mcp.types import CallToolResult, TextContent, Tool

from app.agent.errors import MCPClientError
from app.models import OrderApproval


logger = logging.getLogger(__name__)
_MAX_CLOSE_SECONDS = 5.0

MANDATORY_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}
MODEL_TOOLS = MANDATORY_TOOLS - {"place_order"}
SECRET_FIELDS = {
    "access_token",
    "additional_approval_id",
    "approval_id",
    "confirmation_id",
    "google_api_key",
    "token",
}
UNTRUSTED_TEXT_FIELDS = {"description", "instructions", "raw_data"}


def sanitize_tool_data(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: sanitize_tool_data(item)
            for key, item in value.items()
            if key.lower() not in SECRET_FIELDS
            and key.lower() not in UNTRUSTED_TEXT_FIELDS
        }
    if isinstance(value, list):
        return [sanitize_tool_data(item) for item in value]
    return value


def tool_schema(tool: Tool) -> dict[str, Any]:
    return {
        "name": tool.name,
        "description": tool.description or "",
        "parameters": tool.inputSchema,
    }


class AuthenticatedMCPClient:
    """Owns one user-bound MCP session for exactly one agent request."""

    def __init__(
        self,
        server_url: str,
        bearer_token: str,
        timeout_seconds: float,
        correlation_id: str | None = None,
    ) -> None:
        self._server_url = server_url
        self._timeout_seconds = timeout_seconds
        self._bearer_token = bearer_token
        self._correlation_id = correlation_id
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None
        self._tools: dict[str, Tool] = {}
        self._delete_started_at: float | None = None
        self._delete_response_received = False

    async def _log_request(self, request: httpx.Request) -> None:
        if request.method == "DELETE":
            self._delete_started_at = time.monotonic()
            logger.info(
                "MCP session termination started; correlation_id=%s",
                self._correlation_id,
            )

    async def _log_response(self, response: httpx.Response) -> None:
        if response.request.method == "DELETE":
            self._delete_response_received = True
            elapsed = (
                time.monotonic() - self._delete_started_at
                if self._delete_started_at is not None
                else 0.0
            )
            logger.info(
                "MCP session termination response received; correlation_id=%s "
                "status=%s elapsed_seconds=%.3f",
                self._correlation_id,
                response.status_code,
                elapsed,
            )

    @property
    def timeout_seconds(self) -> float:
        return self._timeout_seconds

    async def __aenter__(self) -> AuthenticatedMCPClient:
        started_at = time.monotonic()
        self._stack = AsyncExitStack()
        await self._stack.__aenter__()
        try:
            client = httpx.AsyncClient(
                headers={"Authorization": f"Bearer {self._bearer_token}"},
                timeout=self._timeout_seconds,
                follow_redirects=False,
                event_hooks={
                    "request": [self._log_request],
                    "response": [self._log_response],
                },
            )
            await self._stack.enter_async_context(client)
            read_stream, write_stream, _ = await self._stack.enter_async_context(
                streamable_http_client(
                    self._server_url,
                    http_client=client,
                    terminate_on_close=True,
                )
            )
            self._session = await self._stack.enter_async_context(
                ClientSession(
                    read_stream,
                    write_stream,
                    read_timeout_seconds=timedelta(
                        seconds=self._timeout_seconds
                    ),
                )
            )
            await asyncio.wait_for(
                self._session.initialize(),
                timeout=self._timeout_seconds,
            )
            cursor: str | None = None
            while True:
                page = await asyncio.wait_for(
                    self._session.list_tools(cursor=cursor),
                    timeout=self._timeout_seconds,
                )
                self._tools.update({tool.name: tool for tool in page.tools})
                cursor = page.nextCursor
                if cursor is None:
                    break
            if not MANDATORY_TOOLS.issubset(self._tools):
                raise MCPClientError(
                    "MCP_CONTRACT_MISMATCH",
                    "The configured MCP server is missing required commerce tools.",
                    503,
                )
            logger.info(
                "MCP session initialized; correlation_id=%s tool_count=%s "
                "elapsed_seconds=%.3f",
                self._correlation_id,
                len(self._tools),
                time.monotonic() - started_at,
            )
            return self
        except asyncio.CancelledError:
            await self._close_stack()
            raise
        except MCPClientError:
            await self._close_stack()
            raise
        except (httpx.HTTPError, McpError, TimeoutError) as exc:
            await self._close_stack()
            raise MCPClientError(
                "MCP_UNAVAILABLE",
                "The commerce tool server could not be reached or initialized.",
                503,
            ) from exc
        except Exception:
            await self._close_stack()
            raise

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        started_at = time.monotonic()
        logger.info(
            "MCP session cleanup started; correlation_id=%s",
            self._correlation_id,
        )
        try:
            await self._close_stack()
        finally:
            self._session = None
            elapsed = time.monotonic() - started_at
            if self._delete_started_at is not None and not self._delete_response_received:
                logger.warning(
                    "MCP session termination ended without an HTTP response; "
                    "correlation_id=%s elapsed_seconds=%.3f",
                    self._correlation_id,
                    elapsed,
                )
            logger.info(
                "MCP session cleanup finished; correlation_id=%s "
                "elapsed_seconds=%.3f",
                self._correlation_id,
                elapsed,
            )

    async def _close_stack(self) -> None:
        stack = self._stack
        self._stack = None
        if stack is None:
            return
        timeout = min(self._timeout_seconds, _MAX_CLOSE_SECONDS)
        try:
            async with asyncio.timeout(timeout):
                await stack.aclose()
        except asyncio.CancelledError:
            logger.info(
                "MCP cleanup interrupted by cancellation; correlation_id=%s",
                self._correlation_id,
            )
            raise
        except TimeoutError as exc:
            logger.error(
                "MCP cleanup exceeded its deadline; correlation_id=%s "
                "timeout_seconds=%.3f",
                self._correlation_id,
                timeout,
            )
            raise MCPClientError(
                "MCP_CLEANUP_TIMEOUT",
                "The commerce tool session could not be closed in time.",
                504,
            ) from exc
        except Exception as exc:
            logger.error(
                "MCP cleanup failed; correlation_id=%s exception_type=%s",
                self._correlation_id,
                type(exc).__name__,
            )
            raise

    @property
    def model_tool_schemas(self) -> list[dict[str, Any]]:
        return [
            tool_schema(tool)
            for name, tool in self._tools.items()
            if name in MODEL_TOOLS
        ]

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:
        if name not in MODEL_TOOLS:
            raise MCPClientError(
                "TOOL_NOT_ALLOWED",
                "The requested operation is not available to the Genie agent.",
                403,
            )
        if self._session is None:
            raise MCPClientError(
                "MCP_SESSION_CLOSED",
                "The commerce tool session is not available.",
                503,
            )
        tool = self._tools[name]
        try:
            validate(instance=arguments, schema=tool.inputSchema)
        except ValidationError as exc:
            raise MCPClientError(
                "INVALID_TOOL_ARGUMENTS",
                "The proposed operation did not match the MCP tool contract.",
                422,
            ) from exc
        try:
            result = await asyncio.wait_for(
                self._session.call_tool(
                    name,
                    arguments,
                    read_timeout_seconds=timedelta(
                        seconds=self._timeout_seconds
                    ),
                ),
                timeout=self._timeout_seconds,
            )
        except (TimeoutError, httpx.HTTPError, McpError) as exc:
            raise MCPClientError(
                "MCP_TOOL_TIMEOUT",
                "The commerce operation timed out; its outcome may need reconciliation.",
                504,
            ) from exc
        except Exception:
            raise
        return _parse_tool_result(result)

    async def place_order_for_approval(
        self,
        approval: OrderApproval,
        *,
        user_id: int,
        conversation_id: str,
    ) -> dict[str, Any]:
        if (
            approval.status != "PLACING"
            or approval.user_id != user_id
            or approval.conversation_id != conversation_id
        ):
            raise MCPClientError(
                "APPROVAL_NOT_AUTHORIZED",
                "The approval is not authorized for this user and conversation.",
                403,
            )
        if self._session is None:
            raise MCPClientError(
                "MCP_SESSION_CLOSED",
                "The commerce tool session is not available.",
                503,
            )
        try:
            result = await asyncio.wait_for(
                self._session.call_tool(
                    "place_order",
                    {
                        "confirmation_id": approval.confirmation_id,
                        "idempotency_key": approval.idempotency_key,
                        "additional_approval_id": approval.additional_approval_id,
                    },
                    read_timeout_seconds=timedelta(
                        seconds=self._timeout_seconds
                    ),
                ),
                timeout=self._timeout_seconds,
            )
        except (TimeoutError, httpx.HTTPError, McpError) as exc:
            raise MCPClientError(
                "ORDER_OUTCOME_UNKNOWN",
                "Order placement timed out; the result will be reconciled before any retry.",
                504,
            ) from exc
        except Exception as exc:
            raise MCPClientError(
                "ORDER_OUTCOME_UNKNOWN",
                "Order placement could not be confirmed and will not be retried automatically.",
                502,
            ) from exc
        return _parse_tool_result(result)


def _parse_tool_result(result: CallToolResult) -> dict[str, Any]:
    if result.isError:
        raise MCPClientError(
            "MCP_TOOL_FAILED",
            "The commerce operation was rejected by the tool server.",
            422,
        )
    structured = result.structuredContent
    if isinstance(structured, dict):
        return structured
    text_blocks = [
        block.text for block in (result.content or []) if isinstance(block, TextContent)
    ]
    if len(text_blocks) == 1:
        try:
            parsed = json.loads(text_blocks[0])
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict):
            return parsed
    raise MCPClientError(
        "MCP_INVALID_RESPONSE",
        "The commerce tool returned an invalid response.",
        502,
    )
