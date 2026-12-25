"""Fixture feeds through the whole ingestion service into a migrated PostgreSQL."""
import threading
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select, text

from app.models import Article, IngestionRun, IngestionSourceLog, NewsSource
from ingestion_support import db, migrated_url, serve, source  # noqa: F401
from spandanam_ingestion import persistence, runner
from spandanam_ingestion.deduplicator import drop_known
from spandanam_ingestion.errors import FetchError, RunAlreadyActive
from spandanam_ingestion.fetcher import FetchResult, Validators
from spandanam_ingestion.normalizer import NormalizedArticle
from spandanam_ingestion.run_lock import RunLock
from spandanam_ingestion.runner import run_ingestion, start_background_run

ONE, TWO, BAD = source("one"), source("two", language=None), source("bad")
FEEDS = {ONE.feed_url: "malayalam_rss.xml", TWO.feed_url: "english_atom.xml", BAD.feed_url: "not_a_feed.html"}


def rows(db, model, order=None):  # noqa: F811
    with db() as session:
        return session.scalars(select(model).order_by(order if order is not None else model.id)).all()


def test_articles_are_stored_with_their_metadata(db):  # noqa: F811
    summary = run_ingestion([ONE], fetch=serve(FEEDS))
    # Five entries: one has no usable link, two share an article URL.
    assert (summary.status, summary.articles_found, summary.articles_inserted,
            summary.duplicates_skipped, summary.error_count) == ("succeeded", 4, 3, 1, 0)
    rain = next(a for a in rows(db, Article) if "rain-1" in a.original_url)
    assert rain.title == "തിരുവനന്തപുരത്ത് ശക്തമായ മഴ; സ്കൂളുകൾക്ക് അവധി"
    assert rain.description == "ജില്ലയിൽ മഞ്ഞ അലർട്ട് & ജാഗ്രത."
    assert rain.original_url.endswith("?id=101&utm_source=rss&utm_medium=feed")
    assert rain.normalized_url == "https://publisher-one.example/news/rain-1?id=101"
    assert rain.language == "ml"
    assert rain.published_at == datetime(2026, 12, 18, 5, 27, 53, tzinfo=UTC)
    undated = next(a for a in rows(db, Article) if "undated-3" in a.original_url)
    assert undated.published_at is None and undated.collected_at is not None


def test_second_run_adds_nothing(db):  # noqa: F811
    run_ingestion([ONE, TWO], fetch=serve(FEEDS))
    before = {a.id for a in rows(db, Article)}
    again = run_ingestion([ONE, TWO], fetch=serve(FEEDS))
    assert (again.articles_found, again.articles_inserted, again.duplicates_skipped) == (6, 0, 6)
    assert {a.id for a in rows(db, Article)} == before


def test_same_link_from_two_publishers_stays_two_articles(db):  # noqa: F811
    summary = run_ingestion([ONE, TWO], fetch=serve({s.feed_url: "malayalam_rss.xml" for s in (ONE, TWO)}))
    assert summary.articles_inserted == 6


def test_database_settles_a_race_the_precheck_missed(db):  # noqa: F811
    article = NormalizedArticle("T", None, "https://a.example/1", "https://a.example/1", None, None)
    now = datetime.now(UTC)
    with db.begin() as session:
        source_id = persistence.sync_sources(session, [ONE])["one"]
    with db.begin() as first, db.begin() as second:
        assert drop_known(first, source_id, [article]) == drop_known(second, source_id, [article]) == [article]
        assert persistence.insert_articles(first, source_id, [article], now) == 1
        first.commit()
        assert persistence.insert_articles(second, source_id, [article], now) == 0
    assert len(rows(db, Article)) == 1


def test_large_batches_fit(db):  # noqa: F811
    items = "".join(f"<item><title>n{i}</title><link>https://a.example/{i}</link></item>" for i in range(8000))
    feed = f'<rss version="2.0"><channel>{items}</channel></rss>'.encode()
    assert run_ingestion([ONE], fetch=serve({ONE.feed_url: feed})).articles_inserted == 8000


def test_one_bad_source_does_not_stop_the_others(db):  # noqa: F811
    timeout = source("slow")
    crash = source("crash")
    feeds = {**FEEDS, timeout.feed_url: FetchError("Timed out"), crash.feed_url: RuntimeError("secret detail")}
    summary = run_ingestion([BAD, timeout, crash, ONE, TWO], fetch=serve(feeds))
    assert (summary.status, summary.error_count, summary.articles_inserted) == ("partial", 3, 5)

    sources = {s.code: s for s in rows(db, NewsSource)}
    logs = {log.source_id: log for log in rows(db, IngestionSourceLog)}
    errors = {code: logs[s.id].error_message for code, s in sources.items()}
    assert errors == {"bad": "Not an RSS or Atom feed", "slow": "Timed out",
                      "crash": "Internal error (RuntimeError)", "one": None, "two": None}
    assert logs[sources["one"].id].status == "succeeded" and logs[sources["bad"].id].status == "failed"
    assert (logs[sources["one"].id].articles_found, logs[sources["one"].id].articles_inserted) == (4, 3)
    assert sources["bad"].last_error and sources["bad"].last_attempt_at and not sources["bad"].last_success_at
    assert sources["one"].last_error is None and sources["one"].last_success_at


def test_a_database_error_in_one_source_is_isolated(db, monkeypatch):  # noqa: F811
    real = persistence.insert_articles

    def broken_for_one(session, source_id, articles, collected_at):
        if "publisher-one" in articles[0].original_url:
            session.execute(text("SELECT 1/0"))
        return real(session, source_id, articles, collected_at)

    monkeypatch.setattr(persistence, "insert_articles", broken_for_one)
    summary = run_ingestion([ONE, TWO], fetch=serve(FEEDS))
    assert (summary.status, summary.articles_inserted) == ("partial", 2)
    [one] = [s for s in rows(db, NewsSource) if s.code == "one"]
    assert one.last_error == "Database error (DataError)"


def test_recovery_clears_the_last_error(db):  # noqa: F811
    assert run_ingestion([ONE], fetch=serve({ONE.feed_url: FetchError("HTTP 503")})).status == "failed"
    run_ingestion([ONE], fetch=serve(FEEDS))
    [row] = rows(db, NewsSource)
    assert row.last_error is None and row.last_success_at
    runs = rows(db, IngestionRun, IngestionRun.started_at)
    assert [r.status for r in runs] == ["failed", "succeeded"]
    assert all(r.completed_at >= r.started_at for r in runs)


def test_configuration_is_synced_and_disabled_sources_are_not_fetched(db):  # noqa: F811
    run_ingestion([ONE, TWO], fetch=serve(FEEDS))
    renamed = source("one", name="പുതിയ പേര്", enabled=False)
    summary = run_ingestion([renamed], fetch=serve({}))
    assert (summary.status, summary.articles_found) == ("succeeded", 0)
    sources = {s.code: s for s in rows(db, NewsSource)}
    assert sources["one"].name == "പുതിയ പേര്"
    assert not sources["one"].is_enabled and not sources["two"].is_enabled  # "two" left the file
    assert len(rows(db, Article)) == 5


def test_unchanged_feeds_are_remembered_only_after_a_successful_save(db):  # noqa: F811
    asked = []

    def fetch(url, validators):
        asked.append(validators)
        if validators:
            return FetchResult(b"", None, url, validators, not_modified=True)
        content = b"broken" if len(asked) == 1 else serve(FEEDS)(url).content
        return FetchResult(content, None, url, Validators(etag="v1"))

    statuses = [run_ingestion([ONE], fetch=fetch).status for _ in range(3)]
    assert statuses == ["failed", "succeeded", "succeeded"]
    assert asked == [None, None, Validators(etag="v1")]
    assert len(rows(db, Article)) == 3


def test_runs_never_overlap(db):  # noqa: F811
    fetching, finish = threading.Event(), threading.Event()

    def slow_fetch(url, validators):
        fetching.set()
        assert finish.wait(10)
        return serve(FEEDS)(url)

    run_id = start_background_run([ONE], fetch=slow_fetch)
    assert fetching.wait(10)
    for attempt in (run_ingestion, start_background_run):  # scheduled and manual share the guard
        with pytest.raises(RunAlreadyActive) as err:
            attempt([ONE], fetch=serve(FEEDS))
        assert err.value.run_id == run_id
    finish.set()
    for thread in threading.enumerate():
        if thread.name == f"ingestion-{run_id}":
            thread.join(10)
    [run] = rows(db, IngestionRun)
    assert (run.id, run.status, run.articles_inserted) == (run_id, "succeeded", 3)
    assert run_ingestion([ONE], fetch=serve(FEEDS)).status == "succeeded"  # the lock was released


def test_run_left_by_a_dead_process_is_closed(db):  # noqa: F811
    with db.begin() as session:
        session.add(IngestionRun(started_at=datetime(2026, 1, 1, tzinfo=UTC), status="running"))
    run_ingestion([ONE], fetch=serve(FEEDS))
    old, new = rows(db, IngestionRun, IngestionRun.started_at)
    assert (old.status, new.status) == ("aborted", "succeeded") and old.completed_at


def test_stop_ends_the_run_between_sources(db):  # noqa: F811
    stop = threading.Event()

    def fetch(url, validators):
        stop.set()
        return serve(FEEDS)(url)

    summary = run_ingestion([ONE, TWO], fetch=fetch, stop=stop)
    assert (summary.status, summary.articles_inserted) == ("aborted", 3)


def test_failing_to_start_releases_the_lock(db, monkeypatch):  # noqa: F811
    with monkeypatch.context() as patch:
        patch.setattr(persistence, "sync_sources", lambda *_: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            run_ingestion([ONE], fetch=serve(FEEDS))
    lock = RunLock.try_acquire()
    assert lock is not None
    lock.release()


def test_command_line_reports_bad_configuration(monkeypatch, capsys, tmp_path):
    from app.core.config import get_ingestion_settings
    monkeypatch.setenv("INGESTION_SOURCES_FILE", str(tmp_path / "missing.yaml"))
    get_ingestion_settings.cache_clear()
    try:
        assert runner.main() == 2
    finally:
        get_ingestion_settings.cache_clear()
    assert "missing.yaml" in capsys.readouterr().err


def test_article_count_matches_run_totals(db):  # noqa: F811
    run_ingestion([ONE, TWO, BAD], fetch=serve(FEEDS))
    with db() as session:
        assert session.scalar(select(func.count(Article.id))) == session.scalar(select(IngestionRun.articles_inserted))
