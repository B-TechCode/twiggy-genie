from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

import jwt

from app.auth.security import decode_access_token
from app.database import SessionLocal
from app.models import User


class JwtBearerMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.session_users: dict[str, int] = {}

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if not path.startswith("/mcp"):
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive=receive)
        authorization = request.headers.get("authorization")
        if not authorization or not authorization.lower().startswith("bearer "):
            await JSONResponse(
                {"detail": "Missing or invalid bearer token"},
                status_code=401,
            )(scope, receive, send)
            return

        token = authorization.split(" ", 1)[1].strip()
        if not token:
            await JSONResponse(
                {"detail": "Missing or invalid bearer token"},
                status_code=401,
            )(scope, receive, send)
            return

        try:
            payload = decode_access_token(token)
            user_id = int(payload["sub"])
        except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
            await JSONResponse(
                {"detail": "Invalid or expired access token"},
                status_code=401,
            )(scope, receive, send)
            return

        with SessionLocal() as db:
            user = db.get(User, user_id)
        if user is None:
            await JSONResponse(
                {"detail": "Invalid or expired access token"},
                status_code=401,
            )(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        session_id = (
            headers.get(b"mcp-session-id", b"").decode("ascii", "ignore")
            or None
        )
        if session_id is not None:
            bound_user = self.session_users.get(session_id)
            if bound_user is not None and bound_user != user_id:
                await JSONResponse(
                    {"detail": "MCP session belongs to another authenticated user"},
                    status_code=403,
                )(scope, receive, send)
                return
            if bound_user is None and request.method != "DELETE":
                await JSONResponse(
                    {"detail": "Unknown or expired MCP session"},
                    status_code=404,
                )(scope, receive, send)
                return

        scope["twiggy_user_id"] = user_id
        if session_id is not None:
            scope["twiggy_mcp_session_id"] = session_id

        async def send_wrapper(message) -> None:
            if message["type"] == "http.response.start":
                response_headers = list(message.get("headers", []))
                response_session_id = next(
                    (
                        value.decode("ascii", "ignore")
                        for name, value in response_headers
                        if name.lower() == b"mcp-session-id"
                    ),
                    None,
                )
                if response_session_id is not None:
                    self.session_users[response_session_id] = user_id
                if request.method == "DELETE" and session_id is not None:
                    self.session_users.pop(session_id, None)
            await send(message)

        await self.app(scope, receive, send_wrapper)