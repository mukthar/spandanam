import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampTZ


class RunStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"  # every enabled source worked
    PARTIAL = "partial"      # some sources failed
    FAILED = "failed"        # every source failed, or the run itself broke
    ABORTED = "aborted"      # the process stopped before the run finished


class SourceStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    started_at: Mapped[datetime] = mapped_column(TimestampTZ)
    completed_at: Mapped[datetime | None] = mapped_column(TimestampTZ)
    status: Mapped[str] = mapped_column(String(20))
    articles_found: Mapped[int] = mapped_column(default=0, server_default="0")
    articles_inserted: Mapped[int] = mapped_column(default=0, server_default="0")
    duplicates_skipped: Mapped[int] = mapped_column(default=0, server_default="0")
    error_count: Mapped[int] = mapped_column(default=0, server_default="0")

    __table_args__ = (Index("ix_ingestion_runs_started_at", started_at.desc()),)


class IngestionSourceLog(Base):
    __tablename__ = "ingestion_source_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ingestion_runs.id"), index=True)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("news_sources.id"))
    status: Mapped[str] = mapped_column(String(20))
    articles_found: Mapped[int] = mapped_column(default=0, server_default="0")
    articles_inserted: Mapped[int] = mapped_column(default=0, server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text)
    attempted_at: Mapped[datetime] = mapped_column(TimestampTZ)

    __table_args__ = (Index("ix_ingestion_source_logs_attempted_at", attempted_at.desc()),)
