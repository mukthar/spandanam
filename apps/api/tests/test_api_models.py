"""The migrated schema matches the models and enforces the TDD's rules."""
import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AdminUser, Article, IngestionSourceLog, NewsSource

API = Path(__file__).resolve().parents[1]


def alembic(url, *args):
    return subprocess.run([sys.executable, "-m", "alembic", *args], cwd=API, capture_output=True, text=True,
                          env={**os.environ, "DATABASE_URL": url}, timeout=60)


@pytest.fixture(scope="module")
def url():
    name = f"models_{uuid.uuid4().hex[:8]}"
    admin = f"postgresql://postgres@127.0.0.1:{os.environ['PGPORT']}/postgres"
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}" OWNER spandanam')
    db_url = os.environ["DATABASE_URL"].rsplit("/", 1)[0] + f"/{name}"
    up = alembic(db_url, "upgrade", "head")
    assert up.returncode == 0, up.stderr
    yield db_url
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def session(url):
    engine = create_engine(url)
    with Session(engine) as s:
        yield s
    engine.dispose()


def article(source, url):
    return Article(source_id=source.id, title="വാർത്ത", original_url=url, normalized_url=url,
                   collected_at=datetime.now(UTC))


def news_source(session):
    source = NewsSource(code=uuid.uuid4().hex, name="S", feed_url="https://s.example/rss")
    session.add(source)
    session.flush()
    return source


def test_migrations_match_the_models(url):
    result = alembic(url, "check")
    assert result.returncode == 0, result.stdout + result.stderr


def test_downgrade_and_upgrade_again(url):
    for args in (("downgrade", "0001"), ("upgrade", "head")):
        result = alembic(url, *args)
        assert result.returncode == 0, result.stderr


def test_feed_and_log_indexes_exist(session):
    inspector = inspect(session.connection())
    names = {i["name"] for t in ("articles", "ingestion_runs", "ingestion_source_logs")
             for i in inspector.get_indexes(t)}
    assert {"ix_articles_published_at", "ix_articles_source_id", "ix_articles_collected_at",
            "ix_ingestion_runs_started_at", "ix_ingestion_source_logs_run_id",
            "ix_ingestion_source_logs_attempted_at"} <= names


def test_same_url_is_unique_per_source_only(session):
    one, two = news_source(session), news_source(session)
    session.add_all([article(one, "https://a.example/1"), article(two, "https://a.example/1")])
    session.flush()
    session.add(article(one, "https://a.example/1"))
    with pytest.raises(IntegrityError, match="uq_articles_source_id_normalized_url"):
        session.flush()


@pytest.mark.parametrize("row", [
    Article(source_id=uuid.uuid4(), title="t", original_url="u", normalized_url="u", collected_at=datetime.now(UTC)),
    IngestionSourceLog(run_id=uuid.uuid4(), source_id=uuid.uuid4(), status="failed", attempted_at=datetime.now(UTC)),
])
def test_foreign_keys_are_enforced(session, row):
    session.add(row)
    with pytest.raises(IntegrityError, match="fk_"):
        session.flush()


def test_admin_email_is_unique(session):
    session.add_all([AdminUser(email="a@example.test", password_hash="x") for _ in range(2)])
    with pytest.raises(IntegrityError, match="uq_admin_users_email"):
        session.flush()
