"""The public feed endpoints against a real migrated database (SP-021 to SP-023)."""
import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.core.database import get_db
from app.main import app
from app.models import Article, NewsSource

API = Path(__file__).resolve().parents[1]
URL = "/api/v1/articles"
NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
TITLE = "തിരുവനന്തപുരത്ത് ‘ശക്തമായ’ മഴ; അവന്\u200d പറഞ്ഞു"  # an old-style chillu, spelled with a joiner


@pytest.fixture(scope="module")
def engine():
    name = f"articles_{uuid.uuid4().hex[:8]}"
    admin = f"postgresql://postgres@127.0.0.1:{os.environ['PGPORT']}/postgres"
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}" OWNER spandanam')
    url = os.environ["DATABASE_URL"].rsplit("/", 1)[0] + f"/{name}"
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=API, check=True,
                   env={**os.environ, "DATABASE_URL": url}, capture_output=True, timeout=60)
    # A server timezone other than UTC must not leak into responses.
    engine = create_engine(url, connect_args={"options": "-c timezone=Asia/Kolkata"})
    yield engine
    engine.dispose()
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def session(engine):
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE ingestion_source_logs, articles, news_sources"))
    with sessionmaker(engine)() as session:
        yield session


@pytest.fixture
def client(engine, session):
    factory = sessionmaker(engine)

    def override():
        with factory() as s:
            yield s

    app.dependency_overrides[get_db] = override
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


def add_source(session, name="Publisher"):
    source = NewsSource(code=uuid.uuid4().hex, name=name, feed_url="https://secret-feed.example/rss",
                        website_url="https://publisher.example")
    session.add(source)
    session.flush()
    return source


def add(session, source, title, published=None, collected=NOW, **fields):
    url = f"https://publisher.example/{uuid.uuid4()}"
    article = Article(source_id=source.id, title=title, original_url=url + "?utm_source=rss", normalized_url=url,
                      published_at=published, collected_at=collected, **fields)
    session.add(article)
    session.commit()
    return article


def test_response_matches_the_contract(client, session):
    source = add_source(session, "മാതൃക")
    article = add(session, source, TITLE, NOW - timedelta(minutes=30), description="വിവരണം", language="ml",
                  image_url="https://publisher.example/p.webp")
    r = client.get(URL)
    assert r.status_code == 200
    assert r.json() == {
        "items": [{
            "id": str(article.id), "title": TITLE, "description": "വിവരണം",
            "original_url": article.original_url, "language": "ml",
            "image_url": "https://publisher.example/p.webp",
            "published_at": "2026-12-20T08:30:00Z", "collected_at": "2026-12-20T09:00:00Z",
            "source": {"id": str(source.id), "name": "മാതൃക", "website_url": "https://publisher.example"},
        }],
        "limit": 30, "offset": 0, "has_more": False,
    }


def test_empty_feed(client):
    assert client.get(URL).json() == {"items": [], "limit": 30, "offset": 0, "has_more": False}


def test_newest_first_across_sources_with_undated_by_collection_time(client, session):
    one, two = add_source(session, "One"), add_source(session, "Two")
    add(session, one, "oldest", NOW - timedelta(hours=5))
    add(session, two, "undated", None, collected=NOW - timedelta(hours=2))
    add(session, two, "newest", NOW - timedelta(hours=1))
    add(session, one, "middle", NOW - timedelta(hours=3))
    # Same published_at: the one collected later comes first.
    add(session, one, "middle, collected later", NOW - timedelta(hours=3), collected=NOW + timedelta(minutes=1))
    titles = [item["title"] for item in client.get(URL).json()["items"]]
    assert titles == ["newest", "undated", "middle, collected later", "middle", "oldest"]


def test_pages_cover_tied_articles_exactly_once(client, session):
    source = add_source(session)
    ids = [str(add(session, source, f"t{n}", NOW).id) for n in range(7)]
    pages = [client.get(URL, params={"limit": 3, "offset": offset}).json() for offset in (0, 3, 6)]
    assert [len(p["items"]) for p in pages] == [3, 3, 1]
    assert [p["has_more"] for p in pages] == [True, True, False]
    assert [item["id"] for p in pages for item in p["items"]] == sorted(ids)


def test_has_more_is_false_when_the_last_page_is_full(client, session):
    source = add_source(session)
    for n in range(4):
        add(session, source, f"t{n}", NOW)
    assert client.get(URL, params={"limit": 2, "offset": 2}).json()["has_more"] is False


@pytest.mark.parametrize("params", [
    {"limit": 0}, {"limit": 101}, {"limit": "x"}, {"offset": -1}, {"offset": 10**30},
])
def test_out_of_range_parameters_use_the_envelope(client, params):
    r = client.get(URL, params=params)
    assert r.status_code == 422
    assert r.json() == {"error": {"code": "invalid_request", "message": "The request parameters are invalid."}}


def test_article_detail(client, session):
    article = add(session, add_source(session), TITLE, None)
    r = client.get(f"{URL}/{article.id}")
    assert r.status_code == 200
    assert r.json() == client.get(URL).json()["items"][0]
    assert r.json()["published_at"] is None


def test_unknown_and_malformed_article_ids(client):
    missing = client.get(f"{URL}/{uuid.uuid4()}")
    assert missing.status_code == 404
    assert missing.json() == {"error": {"code": "not_found", "message": "Article not found."}}
    assert client.get(f"{URL}/not-a-uuid").json()["error"]["code"] == "invalid_request"


@pytest.mark.parametrize("error, status, code", [
    (OperationalError("SELECT secret", {}, Exception("password leaked")), 503, "database_unavailable"),
    (RuntimeError("password leaked"), 500, "internal_error"),
])
def test_failures_never_leak_details(client, error, status, code):
    def broken():
        raise error

    app.dependency_overrides[get_db] = broken
    r = client.get(URL)
    assert r.status_code == status
    assert r.json()["error"]["code"] == code
    assert "leaked" not in r.text and "SELECT" not in r.text


def test_openapi_documents_the_error_envelope(client):
    spec = client.get("/openapi.json").json()
    assert "HTTPValidationError" not in spec["components"]["schemas"]
    for path, operations in spec["paths"].items():
        if path.startswith("/api/v1"):
            for operation in operations.values():
                for status in ("422", "500", "503"):
                    schema = operation["responses"][status]["content"]["application/json"]["schema"]
                    assert schema == {"$ref": "#/components/schemas/ErrorEnvelope"}, (path, status)
