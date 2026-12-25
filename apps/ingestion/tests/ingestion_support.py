"""Shared helpers. Not a conftest.py: tests/acceptance imports its own by that name."""
import os
import subprocess
import sys
import uuid
from pathlib import Path

import psycopg
import pytest
from sqlalchemy import text

from app.core import config, database
from spandanam_ingestion import runner
from spandanam_ingestion.fetcher import FetchResult, Validators
from spandanam_ingestion.sources import SourceConfig

FIXTURES = Path(__file__).parent / "fixtures"
API = Path(__file__).resolve().parents[2] / "api"


def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def source(code: str, **changes) -> SourceConfig:
    return SourceConfig(**{"id": code, "name": code.title(), "language": "ml",
                           "feed_url": f"https://{code.replace('_', '-')}.example/feed", **changes})


def serve(feeds: dict):
    """A stand-in for fetch_feed: feed URL -> fixture name, bytes or an exception to raise."""
    def fetch(url: str, validators: Validators | None = None) -> FetchResult:
        answer = feeds[url]
        if isinstance(answer, BaseException):
            raise answer
        content = answer if isinstance(answer, bytes) else fixture_bytes(answer)
        return FetchResult(content, "application/rss+xml", url, Validators())
    return fetch


def _clear_caches() -> None:
    for cached in (database.get_sessionmaker, database.get_engine, config.get_database_settings,
                   config.get_ingestion_settings):
        cached.cache_clear()


@pytest.fixture(scope="module")
def migrated_url():
    """A new database built by the real migrations, dropped afterwards."""
    name = f"ingest_{uuid.uuid4().hex[:8]}"
    admin = f"postgresql://postgres@127.0.0.1:{os.environ['PGPORT']}/postgres"
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}" OWNER spandanam')
    url = os.environ["DATABASE_URL"].rsplit("/", 1)[0] + f"/{name}"
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=API, check=True,
                   env={**os.environ, "DATABASE_URL": url}, capture_output=True, timeout=60)
    yield url
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def db(migrated_url, monkeypatch):
    """The session factory, pointed at an empty migrated database."""
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    _clear_caches()
    runner._validators.clear()
    with database.get_engine().begin() as conn:
        conn.execute(text("TRUNCATE ingestion_source_logs, ingestion_runs, articles, news_sources"))
    yield database.get_sessionmaker()
    database.get_engine().dispose()
    _clear_caches()


@pytest.fixture
def ingestion_env(monkeypatch):
    """Set ingestion settings for one test."""
    def set_env(**env):
        for key, value in env.items():
            monkeypatch.setenv(key, str(value))
        config.get_ingestion_settings.cache_clear()
    yield set_env
    config.get_ingestion_settings.cache_clear()
