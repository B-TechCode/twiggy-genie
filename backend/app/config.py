from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./twiggy.db"
    jwt_secret_key: str = "change-this-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    frontend_url: str = "http://localhost:5173"
    confirmation_ttl_seconds: int = 300
    delivery_speed_kmh: float = 30.0
    app_env: str = "development"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def model_post_init(self, __context: object) -> None:
        if self.database_url == "sqlite:///./twiggy.db":
            project_db = Path(__file__).resolve().parents[2] / "backend" / "twiggy.db"
            self.database_url = f"sqlite:///{project_db.as_posix()}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
