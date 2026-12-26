from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")


class Settings(BaseSettings):
    database_url: str = "sqlite:///./twiggy.db"
    jwt_secret_key: str = "change-this-in-production-32chars!!!"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    google_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    )
    gemini_model: str = "gemini-3.1-flash-lite"
    mcp_in_process: bool = False
    mcp_server_url: str = "http://127.0.0.1:8000/mcp"
    agent_max_tool_calls: int = Field(default=8, ge=1, le=50)
    agent_max_iterations: int = Field(default=5, ge=1, le=12)
    agent_request_timeout: float = Field(default=30.0, gt=0, le=180)
    agent_total_timeout: float = Field(default=120.0, gt=0, le=600)
    agent_llm_max_retries: int = Field(default=2, ge=0, le=5)
    agent_retry_base_delay: float = Field(default=0.5, ge=0, le=10)
    agent_retry_max_delay: float = Field(default=4.0, gt=0, le=30)
    agent_enabled: bool = False
    frontend_url: str = "http://localhost:5173"
    confirmation_ttl_seconds: int = 300
    delivery_speed_kmh: float = 30.0
    order_accepted_minutes: int = 5
    order_preparing_minutes: int = 10
    order_out_for_delivery_minutes: int = 15
    order_delivered_minutes: int = 25
    app_env: str = "development"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    @field_validator("mcp_server_url")
    @classmethod
    def validate_mcp_server_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.port == 0
            or parsed.path != "/mcp"
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "MCP_SERVER_URL must be an HTTP(S) URL to the exact /mcp endpoint."
            )
        if parsed.scheme == "http" and parsed.hostname not in LOOPBACK_HOSTS:
            raise ValueError("MCP_SERVER_URL must use HTTPS except for localhost.")
        return value

    def model_post_init(self, __context: object) -> None:
        if self.mcp_in_process and urlsplit(self.mcp_server_url).hostname not in LOOPBACK_HOSTS:
            raise ValueError("MCP_IN_PROCESS requires a loopback MCP_SERVER_URL.")
        if self.database_url == "sqlite:///./twiggy.db":
            project_db = Path(__file__).resolve().parents[2] / "backend" / "twiggy.db"
            self.database_url = f"sqlite:///{project_db.as_posix()}"
        if self.app_env.lower() == "production":
            placeholder_secrets = {
                "change-this-in-production",
                "change-this-in-production-32chars!!!",
                "replace-with-a-long-random-secret",
            }
            if (
                not self.jwt_secret_key
                or self.jwt_secret_key in placeholder_secrets
                or len(self.jwt_secret_key) < 32
            ):
                raise ValueError(
                    "A secure JWT_SECRET_KEY with at least 32 characters is required "
                    "when APP_ENV=production"
                )


@lru_cache
def get_settings() -> Settings:
    return Settings()
