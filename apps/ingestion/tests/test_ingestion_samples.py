"""The development-only sample articles."""
from datetime import UTC, datetime

from ingestion_support import db, ingestion_env, migrated_url, serve, source  # noqa: F401
from sqlalchemy import func, select

from app.models import Article, NewsSource
from spandanam_ingestion import runner, sample_articles

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)


def count(db):
    with db() as session:
        return session.scalar(select(func.count()).select_from(Article))


def test_samples_are_labelled_disabled_and_link_only_to_example_com(db):
    with db.begin() as session:
        added = sample_articles.add_samples(session, NOW)
    assert added > 60  # enough for more than two pages
    with db() as session:
        for row in session.scalars(select(NewsSource)):
            assert not row.is_enabled
            assert "സാമ്പിൾ" in row.name or "Sample" in row.name
        articles = session.scalars(select(Article)).all()
    assert all(a.original_url.startswith("https://example.com/") for a in articles)
    assert len({a.title for a in articles}) == len(articles)
    assert sum(a.published_at is None for a in articles) == 1


def test_adding_twice_adds_nothing(db):
    with db.begin() as session:
        added = sample_articles.add_samples(session, NOW)
    with db.begin() as session:
        assert sample_articles.add_samples(session, datetime.now(UTC)) == 0
    assert count(db) == added


def test_clear_keeps_ingested_articles(db):
    runner.run_ingestion([source("publisher_one")],
                         fetch=serve({"https://publisher-one.example/feed": "malayalam_rss.xml"}))
    real = count(db)
    assert real > 0
    with db.begin() as session:
        added = sample_articles.add_samples(session, NOW)
    with db.begin() as session:
        assert sample_articles.clear_samples(session) == added
    assert count(db) == real


def test_refused_in_production(db, ingestion_env, capsys):
    ingestion_env(APP_ENV="production")
    assert sample_articles.main([]) == 2
    assert "production" in capsys.readouterr().err
    assert count(db) == 0
