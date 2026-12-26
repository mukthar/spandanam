"""Read-only story queries for the public feed. Ingestion decides which articles form a story."""
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import Article

TOP_AGE = timedelta(hours=24)
TOP_SOURCES = 2

_story_id = func.coalesce(Article.story_id, Article.id)  # an article on its own is its own story
_time = func.coalesce(Article.published_at, Article.collected_at)


@dataclass(frozen=True)
class Story:
    id: uuid.UUID
    articles: Sequence[Article]  # newest first, never empty

    @property
    def source_count(self) -> int:
        return len({article.source_id for article in self.articles})


@dataclass(frozen=True)
class Cursor:
    """Where a page ended: the sort values of its last story's newest article.

    Pages continue from a place in time, not from an offset, because stories join, split and move
    to the top between two requests, and an offset would then skip some.
    """
    time: datetime
    collected_at: datetime
    article_id: uuid.UUID

    def __str__(self) -> str:
        return "_".join((self.time.astimezone(UTC).isoformat(), self.collected_at.astimezone(UTC).isoformat(),
                         str(self.article_id)))

    @classmethod
    def parse(cls, value: str) -> "Cursor":
        try:
            time, collected_at, article_id = value.split("_")
            times = [datetime.fromisoformat(time), datetime.fromisoformat(collected_at)]
            if any(t.tzinfo is None for t in times):
                raise ValueError
            return cls(*(t.astimezone(UTC) for t in times), uuid.UUID(article_id))
        except (ValueError, OverflowError):
            raise ValueError("not a cursor from this API") from None


def _load(session: Session, story_ids: Sequence[uuid.UUID]) -> list[Story]:
    articles = defaultdict(list)
    for article in session.scalars(
            select(Article).options(joinedload(Article.source, innerjoin=True))
            .where(or_(Article.story_id.in_(story_ids),
                       and_(Article.story_id.is_(None), Article.id.in_(story_ids))))
            .order_by(_time.desc(), Article.collected_at.desc(), Article.id)):
        articles[article.story_id or article.id].append(article)
    return [Story(story_id, articles[story_id]) for story_id in story_ids if story_id in articles]


def list_stories(session: Session, *, limit: int, after: Cursor | None) -> tuple[list[Story], Cursor | None]:
    """One page, in the order of each story's newest article, and where the next page starts."""
    ranked = select(
        _story_id.label("story_id"), Article.id, _time.label("time"), Article.collected_at,
        func.row_number().over(partition_by=_story_id,
                               order_by=(_time.desc(), Article.collected_at.desc(), Article.id)).label("place"),
    ).subquery()
    newest = ranked.c
    statement = (select(ranked).where(newest.place == 1)
                 .order_by(newest.time.desc(), newest.collected_at.desc(), newest.id).limit(limit + 1))
    if after is not None:
        statement = statement.where(or_(
            newest.time < after.time,
            and_(newest.time == after.time, newest.collected_at < after.collected_at),
            and_(newest.time == after.time, newest.collected_at == after.collected_at, newest.id > after.article_id)))
    rows = session.execute(statement).all()
    page = rows[:limit]
    following = Cursor(page[-1].time, page[-1].collected_at, page[-1].id) if len(rows) > limit else None
    return _load(session, [row.story_id for row in page]), following


def top_stories(session: Session, *, limit: int, now: datetime) -> list[Story]:
    """Stories still being reported on, the ones most publishers cover first."""
    sources, latest = func.count(Article.source_id.distinct()), func.max(_time)
    return _load(session, session.scalars(
        select(Article.story_id).where(Article.story_id.is_not(None)).group_by(Article.story_id)
        .having(sources >= TOP_SOURCES, latest >= now - TOP_AGE)
        .order_by(sources.desc(), latest.desc(), Article.story_id).limit(limit)).all())
