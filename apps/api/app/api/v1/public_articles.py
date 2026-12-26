"""Public feed endpoints (SP-021, SP-022)."""
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.articles import ArticleOut, ArticlePage
from app.schemas.errors import ErrorEnvelope
from app.services import articles

router = APIRouter(prefix="/articles", tags=["articles"])

Database = Annotated[Session, Depends(get_db)]


@router.get("")
def list_articles(
    db: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    # The upper bound keeps absurd values away from PostgreSQL's bigint.
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> ArticlePage:
    """Articles from every publisher in one feed, newest first."""
    items, has_more = articles.list_articles(db, limit=limit, offset=offset)
    return ArticlePage(items=[ArticleOut.model_validate(item) for item in items],
                       limit=limit, offset=offset, has_more=has_more)


@router.get("/{article_id}", responses={404: {"model": ErrorEnvelope, "description": "Unknown article."}})
def get_article(article_id: uuid.UUID, db: Database) -> ArticleOut:
    """One article's metadata. The full text stays with its publisher."""
    article = articles.get_article(db, article_id)
    if article is None:
        raise HTTPException(404, "Article not found.")
    return ArticleOut.model_validate(article)
