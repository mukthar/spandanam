"""The public feed with each story shown once, however many publishers cover it."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import AfterValidator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.base import utcnow
from app.schemas.stories import StoryOut, StoryPage, TopStories
from app.services import stories

router = APIRouter(prefix="/stories", tags=["stories"])

Database = Annotated[Session, Depends(get_db)]


def _cursor(value: str) -> str:
    stories.Cursor.parse(value)
    return value


@router.get("")
def list_stories(
    db: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    cursor: Annotated[str | None, AfterValidator(lambda v: v if v is None else _cursor(v)),
                      Query(description="next_cursor of the page before this one.")] = None,
) -> StoryPage:
    """Every story, the one with the newest article first."""
    after = None if cursor is None else stories.Cursor.parse(cursor)
    items, following = stories.list_stories(db, limit=limit, after=after)
    return StoryPage(items=[StoryOut.model_validate(item) for item in items],
                     next_cursor=None if following is None else str(following))


@router.get("/top")
def list_top_stories(db: Database, limit: Annotated[int, Query(ge=1, le=20)] = 5) -> TopStories:
    """Stories from the last day that several publishers cover, most publishers first."""
    items = stories.top_stories(db, limit=limit, now=utcnow())
    return TopStories(items=[StoryOut.model_validate(item) for item in items])
