"""Typed settings, read from the environment (and a local .env outside tests).

Secrets are SecretStr so they never show up in a repr, a log line or an error.
A missing or invalid setting stops the process with a message that names the
setting but never echoes any value.
"""
import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, ValidationError, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]


def _env_file() -> Path | None:
    # Tests (APP_ENV=test) see only the environment check.sh builds from tests/fake.env.
    if os.environ.get("APP_ENV") == "test":
        return None
    return REPO_ROOT / ".env"


class SettingsError(RuntimeError):
    """Configuration is missing or invalid. The message never contains values."""


class DatabaseSettings(BaseSettings):
    """The part of the settings that the API, ingestion and Alembic all share."""

    model_config = SettingsConfigDict(env_file=_env_file(), extra="ignore")

    database_url: SecretStr = Field(alias="DATABASE_URL")


class Settings(DatabaseSettings):
    app_env: str = Field(default="development", alias="APP_ENV")
    session_secret: SecretStr = Field(alias="SESSION_SECRET", min_length=32)
    allowed_origins: str = Field(default="http://localhost:3000", alias="ALLOWED_ORIGINS")

    @field_validator("session_secret")
    @classmethod
    def not_a_placeholder(cls, value: SecretStr) -> SecretStr:
        if "change-me" in value.get_secret_value():
            raise ValueError("still the .env.example placeholder; generate a random value")
        return value

    @property
    def allowed_origin_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


class BootstrapSettings(DatabaseSettings):
    """For `python -m app.bootstrap_admin` only, so the running API never holds this password."""

    email: str = Field(default="", alias="ADMIN_BOOTSTRAP_EMAIL")
    password: SecretStr = Field(default=SecretStr(""), alias="ADMIN_BOOTSTRAP_PASSWORD")


class IngestionSettings(DatabaseSettings):
    """What the feed fetcher needs, whether the scheduler or the API started the run."""

    app_env: str = Field(default="development", alias="APP_ENV")
    # Sent in the User-Agent so a publisher can reach whoever runs this copy.
    contact: str = Field(default="", alias="INGESTION_CONTACT", pattern=r"^[\x20-\x7e]*$")
    sources_file: Path = Field(default=REPO_ROOT / "apps/ingestion/config/sources.yaml",
                               alias="INGESTION_SOURCES_FILE")
    # Lets tests and the verify skill fetch fixture feeds from this machine.
    allow_loopback: bool = Field(default=False, alias="INGESTION_ALLOW_LOOPBACK")

    @field_validator("allow_loopback")
    @classmethod
    def loopback_only_in_tests(cls, value: bool, info: ValidationInfo) -> bool:
        if value and info.data.get("app_env") != "test":
            raise ValueError("only allowed when APP_ENV=test, because it weakens the SSRF guard")
        return value


def _load[T: BaseSettings](cls: type[T]) -> T:
    try:
        return cls()
    except ValidationError as exc:
        problems = []
        for err in exc.errors():
            name = str(err["loc"][0]) if err["loc"] else "?"
            problems.append(f"{name} ({'missing' if err['type'] == 'missing' else err['msg']})")
        # "from None" drops the pydantic error, whose text includes the input values.
        raise SettingsError(
            "Invalid configuration: " + ", ".join(problems)
            + ". Set it in the environment or in .env (see .env.example)."
        ) from None


@lru_cache
def get_settings() -> Settings:
    return _load(Settings)


@lru_cache
def get_database_settings() -> DatabaseSettings:
    return _load(DatabaseSettings)


@lru_cache
def get_bootstrap_settings() -> BootstrapSettings:
    return _load(BootstrapSettings)


@lru_cache
def get_ingestion_settings() -> IngestionSettings:
    return _load(IngestionSettings)
