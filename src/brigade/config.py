"""Settings for the Brigade service. Every value has a local default and an environment name."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BRIGADE_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./brigade.db"
    """SQLAlchemy URL. Tests use a temporary file; nothing needs a database server."""

    session_ttl: timedelta = timedelta(hours=12)
    """How long a sign-in lasts before the user must sign in again."""

    max_failed_logins: int = Field(default=5, ge=1)
    """Failed passwords in a row before the account is locked."""

    lockout: timedelta = timedelta(minutes=15)
    """How long a locked account stays locked."""

    cookie_secure: bool = False
    """Send the session cookie over HTTPS only. On in any deployment; off for local runs."""

    coverage_target_min: float = Field(default=8.0, gt=0)
    """Default response-time target for the coverage view, in minutes."""

    cors_origins: list[str] = ["http://localhost:5173"]
    """Origins the browser app may call from during development."""

    fixture_path: Path = Path(__file__).parent / "fixtures" / "toy_country.json"

    @field_validator("session_ttl", "lockout", mode="before")
    @classmethod
    def _seconds(cls, value: object) -> object:
        """Accept a plain number of seconds from the environment."""
        if isinstance(value, str) and value.strip().isdigit():
            return timedelta(seconds=int(value))
        return value

    @field_validator("session_ttl", "lockout")
    @classmethod
    def _positive(cls, value: timedelta) -> timedelta:
        if value <= timedelta(0):
            raise ValueError("durations must be positive")
        return value
