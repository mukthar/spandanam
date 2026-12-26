"""Admin requests and responses (TDD section 9).

packages/shared-types/admin.ts mirrors the responses for the web app; change both together.
"""
import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints

from app.models import RunStatus, SourceStatus
from app.schemas.articles import UtcDatetime
from app.schemas.errors import ErrorEnvelope

# Stored and compared in lower case. The shape check is loose on purpose: nothing is mailed to it.
Email = Annotated[str, StringConstraints(
    strip_whitespace=True, to_lower=True, max_length=320,
    pattern=r"^[^\x00-\x20\x7f@]+@[^\x00-\x20\x7f@]+$")]


class LoginRequest(BaseModel):
    email: Email
    password: Annotated[SecretStr, Field(min_length=1, max_length=256)]


class AdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: RunStatus
    started_at: UtcDatetime
    completed_at: UtcDatetime | None
    articles_found: int
    articles_inserted: int
    duplicates_skipped: int
    error_count: int


class Dashboard(BaseModel):
    articles_total: int
    articles_last_24h: int
    latest_run: RunOut | None


class SourceStatusOut(BaseModel):
    code: str
    name: str
    feed_url: str
    website_url: str | None
    language: str | None
    enabled: bool
    last_attempt_at: UtcDatetime | None
    last_success_at: UtcDatetime | None
    last_error: str | None


class SourceList(BaseModel):
    items: list[SourceStatusOut]


class RunPage(BaseModel):
    items: list[RunOut]
    limit: int
    offset: int
    has_more: bool


class LogSource(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str


class IngestionLogOut(BaseModel):
    id: uuid.UUID
    run_id: uuid.UUID
    source: LogSource
    status: SourceStatus
    articles_found: int
    articles_inserted: int
    error_message: str | None
    attempted_at: UtcDatetime


class IngestionLogPage(BaseModel):
    items: list[IngestionLogOut]
    limit: int
    offset: int
    has_more: bool


class RefreshAccepted(BaseModel):
    run_id: uuid.UUID


class RefreshConflict(ErrorEnvelope):
    """The usual error envelope, plus the run that is in the way."""

    # Null for the instant between a run taking the lock and writing its record.
    active_run_id: uuid.UUID | None
