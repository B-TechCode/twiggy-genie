
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
import app.models
from app.api.auth import router as auth_router
from app.api.commerce import router as commerce_router

settings = get_settings()


app = FastAPI(
    title="Twiggy Genie API",
    description=(
        "MCP-powered Agentic AI food ordering platform "
        "built for India AI Open 2026."
    ),
    version="1.0.0",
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
