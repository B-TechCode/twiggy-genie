from urllib.parse import urlsplit

import httpx

from app.config import LOOPBACK_HOSTS


def target_summary(url: str, in_process: bool) -> str:
    parsed = urlsplit(url)
    host = parsed.hostname if parsed.hostname in LOOPBACK_HOSTS else "remote"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    mode = "asgi" if in_process else "network"
    return f"transport={mode} scheme={parsed.scheme} host={host} port={port}"


def transport_options(url: str, in_process: bool) -> dict[str, httpx.AsyncBaseTransport]:
    if not in_process:
        return {}
    if urlsplit(url).hostname not in LOOPBACK_HOSTS:
        raise ValueError("In-process transport requires a loopback target.")
    # Called only during a request, after Uvicorn has loaded the application.
    # Dispatch through the original routes, auth middleware and MCP session manager.
    from app.main import app

    return {"transport": httpx.ASGITransport(app=app, raise_app_exceptions=False)}
