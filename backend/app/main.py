from contextlib import asynccontextmanager
import logging
import os
import time

logger = logging.getLogger("uvicorn.error")
_import_started = time.monotonic()
logger.info("Twiggy startup: importing application modules")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.agent.internal_http import target_summary
import app.models
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.commerce import router as commerce_router
from app.mcp import mcp_http_app, mcp_server

settings = get_settings()
_import_seconds = time.monotonic() - _import_started


@asynccontextmanager
async def lifespan(app: FastAPI):
    port = os.getenv("PORT", "")
    logger.info(
        "Twiggy startup: modules loaded in %.2fs; PORT=%s MCP %s",
        _import_seconds,
        port if port.isdecimal() and len(port) <= 5 else "unset/invalid",
        target_summary(settings.mcp_server_url, settings.mcp_in_process),
    )
    async with mcp_server.session_manager.run():
        logger.info("Twiggy startup: MCP session manager ready; yielding to Uvicorn")
        yield


app = FastAPI(
    title="Twiggy Genie API",
    description=(
        "MCP-powered Agentic AI food ordering platform "
        "built for India AI Open 2026."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(commerce_router)
app.include_router(chat_router)


@app.get("/", tags=["General"])
def root():
    return {
        "message": "Welcome to Twiggy Genie API",
        "version": "1.0.0",
        "docs": "/docs"
    }


@app.get("/api/health", tags=["Health"])
def health_check():
    return {
        "status": "healthy",
        "service": "twiggy-genie-api",
        "version": "1.0.0"
    }


app.mount("/", mcp_http_app, name="mcp")
