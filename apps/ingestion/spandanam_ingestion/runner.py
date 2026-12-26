"""The one ingestion service. The scheduler, the command line and the admin refresh all use it.

    python -m spandanam_ingestion.runner      # one pass over every enabled source

- run_ingestion() does a whole pass and returns when it is finished (scheduler, command line).
- start_background_run() returns the run's id at once and works in a thread (SP-020; the admin
  endpoint in SP-037 calls this).

Both raise RunAlreadyActive instead of overlapping another run.
"""
import logging
import sys
import threading
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import SettingsError
from app.core.database import get_sessionmaker
from app.models import IngestionRun, RunStatus
from app.models.base import utcnow
from spandanam_ingestion import persistence
from spandanam_ingestion.deduplicator import drop_known
from spandanam_ingestion.errors import RunAlreadyActive, SourceConfigError, SourceError
from spandanam_ingestion.fetcher import FetchResult, Validators, fetch_feed
from spandanam_ingestion.logs import configure_logging
from spandanam_ingestion.normalizer import normalize_entry
from spandanam_ingestion.parser import parse_feed
from spandanam_ingestion.run_lock import RunLock
from spandanam_ingestion.sources import SourceConfig, load_sources
from spandanam_ingestion.story_grouping import group_recent

logger = logging.getLogger("spandanam.ingestion")

Fetch = Callable[[str, Validators | None], FetchResult]

# ETag and Last-Modified per feed URL, kept while the process lives. Only remembered after the
# feed's articles are committed, so a failed save is always fetched again in full.
_validators: dict[str, Validators] = {}


@dataclass(frozen=True)
class RunSummary:
    run_id: uuid.UUID
    status: RunStatus
    articles_found: int
    articles_inserted: int
    duplicates_skipped: int
    error_count: int


class _ActiveRun:
    """A started run. It holds the run lock until execute() returns."""

    def __init__(self, sources: Sequence[SourceConfig], fetch: Fetch):
        self._sources = sources
        self._fetch = fetch
        lock = RunLock.try_acquire()
        if lock is None:
            with get_sessionmaker()() as session:
                raise RunAlreadyActive(persistence.active_run_id(session))
        self._lock = lock
        try:
            with get_sessionmaker().begin() as session:
                now = utcnow()
                abandoned = persistence.abort_abandoned_runs(session, now)
                self._source_ids = persistence.sync_sources(session, sources)
                run = IngestionRun(id=uuid.uuid4(), started_at=now, status=RunStatus.RUNNING)
                session.add(run)
                self.id = run.id
        except BaseException:
            lock.release()
            raise
        if abandoned:
            logger.warning("Closed %d run(s) that a stopped process left behind", abandoned)

    def execute(self, stop: threading.Event | None = None) -> RunSummary:
        status = RunStatus.FAILED
        try:
            logger.info("Run started", extra={"run_id": self.id})
            status = self._process_sources(stop)
            if status is not RunStatus.ABORTED:
                self._group_stories()
        except (KeyboardInterrupt, SystemExit):
            status = RunStatus.ABORTED
            raise
        finally:
            try:
                summary = self._finish(status)
            finally:
                self._lock.release()
        return summary

    def _process_sources(self, stop: threading.Event | None) -> RunStatus:
        enabled = [source for source in self._sources if source.enabled]
        failed = 0
        for source in enabled:
            if stop is not None and stop.is_set():
                return RunStatus.ABORTED
            failed += not self._process_source(source)
        if not failed:
            return RunStatus.SUCCEEDED
        return RunStatus.FAILED if failed == len(enabled) else RunStatus.PARTIAL

    def _group_stories(self) -> None:
        """The articles are already saved, so a failure here only leaves them grouped as before."""
        extra = {"run_id": self.id}
        try:
            with get_sessionmaker().begin() as session:
                stories = group_recent(session, utcnow())
            logger.info("Recent stories with several publishers: %d", stories, extra=extra)
        except Exception:
            logger.exception("Could not group the articles into stories", extra=extra)

    def _process_source(self, source: SourceConfig) -> bool:
        """Ingest one source. Whatever goes wrong is recorded against it; the run carries on.

        Only a database that can't even record the failure stops the run.
        """
        source_id = self._source_ids[source.id]
        extra = {"run_id": self.id, "source_id": source.id}
        attempted_at = utcnow()
        try:
            self._ingest(source, source_id, attempted_at, extra)
            return True
        except SourceError as exc:
            error = str(exc)
            logger.warning("Source failed: %s", error, extra=extra)
        except SQLAlchemyError as exc:
            error = f"Database error ({type(exc).__name__})"
            logger.exception("Could not save a source's articles", extra=extra)
        except Exception as exc:
            error = f"Internal error ({type(exc).__name__})"
            logger.exception("Unexpected error while ingesting a source", extra=extra)
        with get_sessionmaker().begin() as session:
            persistence.record_source_result(
                session, run_id=self.id, source_id=source_id, attempted_at=attempted_at,
                completed_at=utcnow(), error=error)
        return False

    def _ingest(self, source: SourceConfig, source_id: uuid.UUID, attempted_at, extra: dict) -> None:
        response = self._fetch(source.feed_url, _validators.get(source.feed_url))
        articles = []
        if not response.not_modified:
            feed = parse_feed(response.content, content_type=response.content_type, url=response.url)
            if feed.recovered:
                logger.warning("Feed is not well-formed XML; used the entries that could be read", extra=extra)
            normalized = [normalize_entry(entry, source_language=source.language, now=attempted_at)
                          for entry in feed.entries]
            articles = [article for article in normalized if article is not None]
            if len(articles) < len(normalized):
                logger.warning("Skipped %d entries without a usable headline or link",
                               len(normalized) - len(articles), extra=extra)
            if normalized and not articles:
                raise SourceError("No entry has a usable headline and link")
        with get_sessionmaker().begin() as session:
            persistence.add_missing_images(session, source_id, articles)
            new = drop_known(session, source_id, articles)
            inserted = persistence.insert_articles(session, source_id, new, utcnow())
            persistence.record_source_result(
                session, run_id=self.id, source_id=source_id, attempted_at=attempted_at,
                completed_at=utcnow(), found=len(articles), inserted=inserted)
        _validators[source.feed_url] = response.validators
        logger.info("Source done: %d found, %d new%s", len(articles), inserted,
                    " (feed unchanged)" if response.not_modified else "", extra=extra)

    def _finish(self, status: RunStatus) -> RunSummary:
        with get_sessionmaker().begin() as session:
            persistence.finish_run(session, self.id, status, utcnow())
            run = session.get_one(IngestionRun, self.id)
            summary = RunSummary(run.id, RunStatus(run.status), run.articles_found,
                                 run.articles_inserted, run.duplicates_skipped, run.error_count)
        logger.info("Run %s: %d found, %d new, %d duplicates, %d failed sources", summary.status,
                    summary.articles_found, summary.articles_inserted, summary.duplicates_skipped,
                    summary.error_count, extra={"run_id": self.id})
        return summary


def run_ingestion(sources: Sequence[SourceConfig] | None = None, *, fetch: Fetch = fetch_feed,
                  stop: threading.Event | None = None) -> RunSummary:
    """Run one pass and wait for it. `stop` ends the run early, between two sources."""
    return _ActiveRun(load_sources() if sources is None else sources, fetch).execute(stop)


def start_background_run(sources: Sequence[SourceConfig] | None = None, *,
                         fetch: Fetch = fetch_feed) -> uuid.UUID:
    """Start a pass in a background thread and return its run id straight away."""
    run = _ActiveRun(load_sources() if sources is None else sources, fetch)

    def work() -> None:
        try:
            run.execute()
        except Exception:
            logger.exception("Background run failed", extra={"run_id": run.id})

    # daemon: stopping the API doesn't wait for slow feeds. The next run closes this one's record.
    threading.Thread(target=work, name=f"ingestion-{run.id}", daemon=True).start()
    return run.id


def main() -> int:
    configure_logging()
    try:
        summary = run_ingestion()
    except (SettingsError, SourceConfigError) as exc:
        print(f"ingestion: {exc}", file=sys.stderr)
        return 2
    except RunAlreadyActive as exc:
        print(f"ingestion: {exc}", file=sys.stderr)
        return 3
    return 0 if summary.status in (RunStatus.SUCCEEDED, RunStatus.PARTIAL) else 1


if __name__ == "__main__":
    sys.exit(main())
