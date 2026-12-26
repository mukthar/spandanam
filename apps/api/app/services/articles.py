"""Read-only article queries for the public feed."""
import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import Article


def list_articles(session: Session, *, limit: int, offset: int) -> tuple[Sequence[Article], bool]:
    """One page, newest first, and whether another page follows it."""
    statement = (
        select(Article)
        .options(joinedload(Article.source, innerjoin=True))
        # Undated articles sort by when they were collected. The id makes ties deterministic,
        # because a whole feed is often collected at the same instant.
        .order_by(func.coalesce(Article.published_at, Article.collected_at).desc(),
                  Article.collected_at.desc(), Article.id)
        .limit(limit + 1)
        .offset(offset)
    )
    rows = session.scalars(statement).all()
    return rows[:limit], len(rows) > limit


def get_article(session: Session, article_id: uuid.UUID) -> Article | None:
    return session.get(Article, article_id, options=[joinedload(Article.source, innerjoin=True)])
