"""All ingestion writes (SP-016 to SP-018). Callers own the transaction."""
import uuid
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import Article, IngestionRun, IngestionSourceLog, NewsSource, RunStatus, SourceStatus
from spandanam_ingestion.normalizer import NormalizedArticle
from spandanam_ingestion.sources import SourceConfig


def sync_sources(session: Session, sources: Sequence[SourceConfig]) -> dict[str, uuid.UUID]:
    """Copy sources.yaml into news_sources and return each code's id.

    A source removed from the file is disabled, not deleted, so its articles keep their publisher.
    """
    rows = {row.code: row for row in session.scalars(select(NewsSource))}
    for source in sources:
        row = rows.get(source.id)
        if row is None:
            row = rows[source.id] = NewsSource(id=uuid.uuid4(), code=source.id)
            session.add(row)
        row.name = source.name
        row.feed_url = source.feed_url
        row.website_url = source.website_url
        row.language = source.language
        row.is_enabled = source.enabled
    configured = {source.id for source in sources}
    for code, row in rows.items():
        if code not in configured:
            row.is_enabled = False
    session.flush()
    return {code: rows[code].id for code in configured}


def insert_articles(session: Session, source_id: uuid.UUID, articles: Sequence[NormalizedArticle],
                    collected_at: datetime) -> int:
    """Insert what is new and return how many rows that was. Conflicts are skipped, not errors."""
    if not articles:
        return 0
    statement = (
        insert(Article)
        .on_conflict_do_nothing(index_elements=["source_id", "normalized_url"])
        .returning(Article.id)
    )
    rows = [{"id": uuid.uuid4(), "source_id": source_id, "collected_at": collected_at,
             "created_at": collected_at, **asdict(article)} for article in articles]
    return len(session.scalars(statement, rows).all())  # SQLAlchemy batches large lists


def record_source_result(session: Session, *, run_id: uuid.UUID, source_id: uuid.UUID,
                         attempted_at: datetime, completed_at: datetime, found: int = 0,
                         inserted: int = 0, error: str | None = None) -> None:
    """Log one source's outcome, update its health and add its counts to the run."""
    session.add(IngestionSourceLog(
        run_id=run_id, source_id=source_id, attempted_at=attempted_at, articles_found=found,
        articles_inserted=inserted, error_message=error,
        status=SourceStatus.FAILED if error else SourceStatus.SUCCEEDED))
    health = {"last_attempt_at": attempted_at, "last_error": error}
    if error is None:
        health["last_success_at"] = completed_at
    session.execute(update(NewsSource).where(NewsSource.id == source_id).values(**health))
    session.execute(update(IngestionRun).where(IngestionRun.id == run_id).values(
        articles_found=IngestionRun.articles_found + found,
        articles_inserted=IngestionRun.articles_inserted + inserted,
        duplicates_skipped=IngestionRun.duplicates_skipped + (found - inserted),
        error_count=IngestionRun.error_count + (1 if error else 0)))


def finish_run(session: Session, run_id: uuid.UUID, status: RunStatus, completed_at: datetime) -> None:
    session.execute(update(IngestionRun)
                    .where(IngestionRun.id == run_id, IngestionRun.status == RunStatus.RUNNING)
                    .values(status=status, completed_at=completed_at))


def abort_abandoned_runs(session: Session, now: datetime) -> int:
    """Close runs whose process died. Only safe while holding the run lock."""
    return session.execute(update(IngestionRun).where(IngestionRun.status == RunStatus.RUNNING)
                           .values(status=RunStatus.ABORTED, completed_at=now)).rowcount


def active_run_id(session: Session) -> uuid.UUID | None:
    return session.scalar(select(IngestionRun.id).where(IngestionRun.status == RunStatus.RUNNING)
                          .order_by(IngestionRun.started_at.desc()).limit(1))
