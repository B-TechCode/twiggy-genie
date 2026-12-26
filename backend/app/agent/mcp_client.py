from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import AsyncExitStack
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

import httpx
from jsonschema import ValidationError, validate
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import McpError
from mcp.types import CallToolResult, TextContent, Tool

from app.agent.errors import MCPClientError
from app.agent.internal_http import target_summary, transport_options
from app.config import LOOPBACK_HOSTS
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


def _failure_summary(error: BaseException) -> str:
    """Bounded diagnostic traversal without exception text, request data or URLs."""
    pending = [error]
    seen: set[int] = set()
    labels = []
    while pending and len(seen) < 16:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        label = type(current).__name__
        if isinstance(current, OSError) and isinstance(current.errno, int):
            label += f"(errno={current.errno})"
        if isinstance(current, httpx.HTTPStatusError):
            label += f"(status={current.response.status_code})"
        labels.append(label)
        if current.__cause__ is not None:
            pending.append(current.__cause__)
        elif current.__context__ is not None and not current.__suppress_context__:
            pending.append(current.__context__)
        if isinstance(current, BaseExceptionGroup):
            pending.extend(reversed(current.exceptions[:16]))
    return ",".join(labels)


class AuthenticatedMCPClient:
    """Owns one user-bound MCP session for exactly one agent request."""

    def __init__(
        self,
        server_url: str,
        bearer_token: str,
        timeout_seconds: float,
        correlation_id: str | None = None,
        *,
        in_process: bool = False,
    ) -> None:
        self._in_process = in_process
        self._server_url = server_url
        self._timeout_seconds = timeout_seconds
        self._bearer_token = bearer_token
        self._correlation_id = correlation_id
        self._stage = "http_client"
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None
        self._tools: dict[str, Tool] = {}
        self._delete_started_at: float | None = None
        self._delete_response_received = False

    async def _log_request(self, request: httpx.Request) -> None:
        logger.info("MCP request; stage=%s method=%s correlation_id=%s",
                    self._stage, request.method, self._correlation_id)
        if request.method == "DELETE":
            self._delete_started_at = time.monotonic()
            logger.info(
                "MCP session termination started; correlation_id=%s",
                self._correlation_id,
            )

    async def _log_response(self, response: httpx.Response) -> None:
        logger.info("MCP response; stage=%s method=%s status=%d correlation_id=%s",
                    self._stage, response.request.method, response.status_code, self._correlation_id)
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
            logger.info("MCP connecting; %s correlation_id=%s",
                        target_summary(self._server_url, self._in_process), self._correlation_id)
            client = httpx.AsyncClient(
                **transport_options(self._server_url, self._in_process),
                trust_env=urlsplit(self._server_url).hostname not in LOOPBACK_HOSTS,
                headers={"Authorization": f"Bearer {self._bearer_token}"},
                timeout=self._timeout_seconds,
                follow_redirects=False,
                event_hooks={
                    "request": [self._log_request],
                    "response": [self._log_response],
                },
            )
            await self._stack.enter_async_context(client)
            self._stage = "transport"
            read_stream, write_stream, _ = await self._stack.enter_async_context(
                streamable_http_client(
                    self._server_url,
                    http_client=client,
                    terminate_on_close=True,
                )
            )
            self._stage = "session"
            self._session = await self._stack.enter_async_context(
                ClientSession(
                    read_stream,
                    write_stream,
                    read_timeout_seconds=timedelta(
                        seconds=self._timeout_seconds
                    ),
                )
            )
            self._stage = "initialize"
            await asyncio.wait_for(
                self._session.initialize(),
                timeout=self._timeout_seconds,
            )
            self._stage = "list_tools"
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
            self._stage = "contract"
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
            self._stage = "ready"
            return self
        except (Exception, asyncio.CancelledError) as exc:
            if not isinstance(exc, asyncio.CancelledError):
                logger.error("MCP initialization failed; stage=%s correlation_id=%s errors=%s",
                             self._stage, self._correlation_id, _failure_summary(exc))
            await self._close_preserving(exc)
            if isinstance(exc, (httpx.HTTPError, McpError, TimeoutError, ExceptionGroup)):
                raise MCPClientError(
                    "MCP_UNAVAILABLE",
                    "The commerce tool server could not be reached or initialized.",
                    503,
                ) from exc
            raise

    async def _close_preserving(self, primary: BaseException | None) -> None:
        # AnyIO contexts must exit in their entering task. A failed SDK child
        # may cancel its parent and only surface the transport error on exit.
        stage, self._stage = self._stage, "cleanup"
        try:
            await self._close_stack()
        except Exception as cleanup:
            if primary is None:
                raise
            task = asyncio.current_task()
            if isinstance(primary, asyncio.CancelledError) and task and not task.cancelling():
                if isinstance(cleanup, ExceptionGroup):
                    logger.error("MCP transport failed; stage=%s correlation_id=%s errors=%s",
                                 stage, self._correlation_id, _failure_summary(cleanup))
                    raise MCPClientError(
                        "MCP_UNAVAILABLE", "The commerce tool connection failed.", 503,
                    ) from cleanup
            # _close_stack logged the secondary failure. Keep the original.
        finally:
            self._session = None

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        started_at = time.monotonic()
        logger.info(
            "MCP session cleanup started; correlation_id=%s",
            self._correlation_id,
        )
        try:
            await self._close_preserving(exc)
        finally:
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
                "MCP cleanup failed; stage=cleanup correlation_id=%s errors=%s",
                self._correlation_id,
                _failure_summary(exc),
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
