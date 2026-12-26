"""Stories: the same news from one or more publishers.

packages/shared-types/articles.ts mirrors these for the web app; change both together.
"""
import uuid

from pydantic import BaseModel, ConfigDict

from app.schemas.articles import ArticleOut


class StoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_count: int
    articles: list[ArticleOut]  # newest first, never empty


class StoryPage(BaseModel):
    items: list[StoryOut]
    next_cursor: str | None


class TopStories(BaseModel):
    items: list[StoryOut]
