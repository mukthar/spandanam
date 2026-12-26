"""Read-only queries behind the admin dashboard (SP-034 to SP-036)."""
from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Article, IngestionRun, IngestionSourceLog, NewsSource, SourceStatus
from app.models.base import utcnow
from app.schemas.admin import Dashboard, IngestionLogOut, LogSource, RunOut, SourceStatusOut
from spandanam_ingestion.sources import SourceConfig


def dashboard(db: Session) -> Dashboard:
    total = db.scalar(select(func.count()).select_from(Article))
    recent = db.scalar(select(func.count()).select_from(Article)
                       .where(Article.collected_at > utcnow() - timedelta(hours=24)))
    latest = db.scalar(_newest_runs().limit(1))
    return Dashboard(articles_total=total, articles_last_24h=recent,
                     latest_run=RunOut.model_validate(latest) if latest else None)


def source_statuses(db: Session, configured: Sequence[SourceConfig]) -> list[SourceStatusOut]:
    """sources.yaml says what is configured; the database adds how each source has been doing.

    A source that no run has seen yet has no row, so its history is empty.
    """
    rows = {row.code: row for row in db.scalars(select(NewsSource))}
    statuses = []
    for source in configured:
        row = rows.get(source.id)
        statuses.append(SourceStatusOut(
            code=source.id, name=source.name, feed_url=source.feed_url, website_url=source.website_url,
            language=source.language, enabled=source.enabled,
            last_attempt_at=row.last_attempt_at if row else None,
            last_success_at=row.last_success_at if row else None,
            last_error=row.last_error if row else None))
    return statuses


def list_runs(db: Session, *, limit: int, offset: int) -> tuple[list[RunOut], bool]:
    rows = db.scalars(_newest_runs().limit(limit + 1).offset(offset)).all()
    return [RunOut.model_validate(row) for row in rows[:limit]], len(rows) > limit


def list_logs(db: Session, *, status: SourceStatus | None, limit: int,
              offset: int) -> tuple[list[IngestionLogOut], bool]:
    statement = (
        select(IngestionSourceLog, NewsSource)
        .join(NewsSource, NewsSource.id == IngestionSourceLog.source_id)
        .order_by(IngestionSourceLog.attempted_at.desc(), IngestionSourceLog.id)
        .limit(limit + 1).offset(offset))
    if status is not None:
        statement = statement.where(IngestionSourceLog.status == status)
    rows = db.execute(statement).all()
    items = [IngestionLogOut(
        id=log.id, run_id=log.run_id, status=log.status, articles_found=log.articles_found,
        articles_inserted=log.articles_inserted, error_message=log.error_message,
        attempted_at=log.attempted_at, source=LogSource.model_validate(source),
    ) for log, source in rows[:limit]]
    return items, len(rows) > limit


def _newest_runs():
    return select(IngestionRun).order_by(IngestionRun.started_at.desc(), IngestionRun.id)
