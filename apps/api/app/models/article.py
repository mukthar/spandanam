import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampTZ, utcnow
from app.models.news_source import NewsSource


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("news_sources.id"))
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    original_url: Mapped[str] = mapped_column(Text)
    normalized_url: Mapped[str] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(10))
    image_url: Mapped[str | None] = mapped_column(Text)  # a link to the publisher's picture, never a copy
    published_at: Mapped[datetime | None] = mapped_column(TimestampTZ)
    collected_at: Mapped[datetime] = mapped_column(TimestampTZ)
    # Articles about the same story share this value. Null: no other publisher has the story.
    # Not a foreign key, because it only labels a group; ingestion works it out again on every run.
    story_id: Mapped[uuid.UUID | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, default=utcnow)

    source: Mapped[NewsSource] = relationship()

    __table_args__ = (
        # The authoritative duplicate rule. Different publishers never collide.
        UniqueConstraint("source_id", "normalized_url", name="uq_articles_source_id_normalized_url"),
        Index("ix_articles_published_at", published_at.desc()),
        Index("ix_articles_source_id", "source_id"),
        Index("ix_articles_collected_at", collected_at.desc()),
        Index("ix_articles_story_id", "story_id"),
    )
