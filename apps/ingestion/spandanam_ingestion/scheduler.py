"""Polls every enabled source every 15 minutes (SP-019).

    python -m spandanam_ingestion.scheduler      # Ctrl+C or SIGTERM stops it cleanly
"""
import logging
import signal
import sys
import threading
from collections.abc import Callable
from datetime import UTC, datetime

from apscheduler.schedulers.background import BackgroundScheduler

from app.core.config import SettingsError
from spandanam_ingestion.errors import RunAlreadyActive, SourceConfigError
from spandanam_ingestion.logs import configure_logging
from spandanam_ingestion.runner import run_ingestion
from spandanam_ingestion.sources import load_sources

POLL_INTERVAL_MINUTES = 15

logger = logging.getLogger("spandanam.ingestion.scheduler")


def build_scheduler(job: Callable[[], None]) -> BackgroundScheduler:
    """Runs `job` now and then every 15 minutes, never twice at once in this process.

    The run lock in the database covers other processes, such as an admin's manual refresh.
    """
    scheduler = BackgroundScheduler(timezone=UTC)
    scheduler.add_job(
        job, "interval", id="poll-feeds", minutes=POLL_INTERVAL_MINUTES,
        next_run_time=datetime.now(UTC),
        max_instances=1,
        coalesce=True,  # after sleep or a long run, catch up with one poll, not many
        misfire_grace_time=POLL_INTERVAL_MINUTES * 60)
    return scheduler


def poll(sources, stop: threading.Event) -> None:
    try:
        run_ingestion(sources, stop=stop)
    except RunAlreadyActive as exc:
        logger.info("Skipped this poll: another run is active", extra={"run_id": exc.run_id})
    except Exception:
        # Typically the database being down. Keep polling, so it recovers by itself.
        logger.exception("Run failed")


def main() -> int:
    configure_logging()
    try:
        sources = load_sources()
    except (SettingsError, SourceConfigError) as exc:
        print(f"ingestion: {exc}", file=sys.stderr)
        return 2

    stop = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: stop.set())
    scheduler = build_scheduler(lambda: poll(sources, stop))
    scheduler.start()
    logger.info("Polling %d sources every %d minutes",
                sum(source.enabled for source in sources), POLL_INTERVAL_MINUTES)
    while not stop.wait(1):  # a short wait, because Windows can't interrupt an endless one
        pass
    logger.info("Stopping after the current source")
    scheduler.shutdown(wait=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
