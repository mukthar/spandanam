"""Public article responses (TDD section 9). Metadata only, never full article text.

packages/shared-types/articles.ts mirrors these for the web app; change both together.
"""
import uuid
from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict

# PostgreSQL answers in the server's own timezone; clients always get UTC ("...Z").
UtcDatetime = Annotated[datetime, AfterValidator(lambda value: value.astimezone(UTC))]


class ArticleSource(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    website_url: str | None


class ArticleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    original_url: str
    language: str | None
    image_url: str | None
    published_at: UtcDatetime | None
    collected_at: UtcDatetime
    source: ArticleSource


class ArticlePage(BaseModel):
    items: list[ArticleOut]
    limit: int
    offset: int
    has_more: bool
