"""The admin API against a real migrated database (SP-030 to SP-037)."""
import functools
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app import bootstrap_admin
from app.api.v1 import admin_ingestion
from app.api.v1.admin_auth import SESSION_COOKIE
from app.core import config, security
from app.main import app
from app.models import AdminSession, AdminUser, Article, IngestionRun, IngestionSourceLog, NewsSource
from app.services import admin_auth
from spandanam_ingestion import runner
from spandanam_ingestion.errors import FetchError
from spandanam_ingestion.fetcher import FetchResult, Validators
from spandanam_ingestion.run_lock import RunLock

sys.path.append(str(Path(__file__).resolve().parents[2] / "ingestion/tests"))
from ingestion_support import db, ingestion_env, migrated_url, serve, source  # noqa: E402, F401

ADMIN = "/api/v1/admin"
ORIGIN = {"Origin": "http://localhost:3000"}
EMAIL, PASSWORD = "admin@example.test", "fake-admin-password-for-tests"
NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
ENVELOPE_401 = {"error": {"code": "unauthenticated", "message": "Sign in to continue."}}


@pytest.fixture
def database(db):  # noqa: F811
    with db.begin() as session:
        session.execute(text("TRUNCATE admin_sessions, admin_users"))
    config.get_bootstrap_settings.cache_clear()
    security.login_limiter.reset()
    yield db
    config.get_bootstrap_settings.cache_clear()


@pytest.fixture
def client(database):
    return TestClient(app, raise_server_exceptions=False, headers=ORIGIN)


@pytest.fixture
def admin(client):
    assert bootstrap_admin.main([]) == 0
    assert login(client).status_code == 200
    return client


def login(client, email=EMAIL, password=PASSWORD, **kwargs):
    return client.post(f"{ADMIN}/login", json={"email": email, "password": password}, **kwargs)


def bootstrap(monkeypatch, *args, **env):
    for key, value in env.items():
        monkeypatch.setenv(f"ADMIN_BOOTSTRAP_{key}", value)
    config.get_bootstrap_settings.cache_clear()
    return bootstrap_admin.main(list(args))


# --- SP-030: bootstrap -----------------------------------------------------------

def test_bootstrap_stores_only_an_argon2id_hash(database, monkeypatch, capsys):
    assert bootstrap(monkeypatch, EMAIL=" Admin@Example.TEST ") == 0
    with database() as session:
        user = session.scalars(select(AdminUser)).one()
    assert user.email == EMAIL and user.is_active
    assert user.password_hash.startswith("$argon2id$") and PASSWORD not in user.password_hash
    out = capsys.readouterr()
    assert PASSWORD not in out.out + out.err


def test_bootstrap_works_once(database, monkeypatch, capsys):
    assert bootstrap(monkeypatch) == 0
    assert bootstrap(monkeypatch, EMAIL="second@example.test") == 2
    assert "already exists" in capsys.readouterr().err
    with database() as session:
        assert session.scalar(select(func.count()).select_from(AdminUser)) == 1


@pytest.mark.parametrize("env, problem", [
    ({"PASSWORD": "change-me"}, "12 to 256 characters"),
    ({"EMAIL": "not-an-email"}, "valid email"),
])
def test_bootstrap_rejects_weak_input(database, monkeypatch, capsys, env, problem):
    assert bootstrap(monkeypatch, **env) == 2
    assert problem in capsys.readouterr().err
    with database() as session:
        assert session.scalar(select(func.count()).select_from(AdminUser)) == 0


def test_bootstrap_asks_for_a_password_that_is_not_set(database, monkeypatch):
    answers = iter(["typed-password-1", "typed-password-2", "typed-password-1", "typed-password-1"])
    monkeypatch.setattr(bootstrap_admin.getpass, "getpass", lambda _: next(answers))
    assert bootstrap(monkeypatch, PASSWORD="") == 2  # the two didn't match
    assert bootstrap(monkeypatch, PASSWORD="") == 0


def test_resetting_the_password_ends_every_session(admin, monkeypatch):
    assert bootstrap(monkeypatch, "--reset-password", PASSWORD="another-fake-password") == 0
    assert admin.get(f"{ADMIN}/me").status_code == 401
    assert login(admin).status_code == 401
    assert login(admin, password="another-fake-password").status_code == 200


def test_reset_needs_an_existing_admin(database, monkeypatch, capsys):
    assert bootstrap(monkeypatch, "--reset-password") == 2
    assert "No administrator" in capsys.readouterr().err


# --- SP-031: login and sessions ----------------------------------------------------

def test_login_sets_a_protected_cookie_and_stores_only_its_hash(client, database):
    bootstrap_admin.main([])
    r = login(client, email="ADMIN@example.test")
    assert r.status_code == 200 and r.json()["email"] == EMAIL and set(r.json()) == {"id", "email"}
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie
    with database() as session:
        stored = session.scalars(select(AdminSession)).one()
    assert stored.token_hash != client.cookies[SESSION_COOKIE] and len(stored.token_hash) == 64
    assert client.get(f"{ADMIN}/me").json() == r.json()


def test_cookie_needs_https_in_production(client, monkeypatch):
    bootstrap_admin.main([])
    monkeypatch.setenv("APP_ENV", "production")
    config.get_settings.cache_clear()
    try:
        assert "secure" in login(client).headers["set-cookie"].lower()
    finally:
        config.get_settings.cache_clear()


def test_failed_logins_look_the_same(client, database):
    bootstrap_admin.main([])
    answers = [login(client, password="wrong"), login(client, email="nobody@example.test")]
    with database.begin() as session:
        session.scalars(select(AdminUser)).one().is_active = False
    answers.append(login(client))
    for r in answers:
        assert r.status_code == 401 and "set-cookie" not in r.headers
        assert r.json() == {"error": {"code": "unauthenticated",
                                      "message": "The email or password is incorrect."}}


def test_malformed_login_does_not_echo_the_password(client):
    r = login(client, email="a\x00@b", password="very-secret")
    assert r.status_code == 422 and "very-secret" not in r.text


def test_login_attempts_are_limited_per_account(client):
    bootstrap_admin.main([])
    assert [login(client, password="wrong").status_code for _ in range(10)] == [401] * 10
    blocked = login(client)  # even the right password has to wait now
    assert blocked.status_code == 429 and blocked.json()["error"]["code"] == "too_many_requests"
    assert login(client, email="other@example.test").status_code == 401


def test_the_limit_forgets_old_attempts():
    limiter = security.LoginLimiter(limit=1, window=0.05)
    assert limiter.allow("a") and not limiter.allow("a")
    time.sleep(0.06)
    assert limiter.allow("a")


def test_logout_ends_the_session_on_the_server(admin):
    token = admin.cookies[SESSION_COOKIE]
    assert admin.post(f"{ADMIN}/logout").status_code == 204
    assert SESSION_COOKIE not in admin.cookies
    assert admin.get(f"{ADMIN}/me", headers={"Cookie": f"{SESSION_COOKIE}={token}"}).status_code == 401


@pytest.mark.parametrize("change", ["expired", "deactivated"])
def test_a_session_can_end_early(admin, database, change):
    with database.begin() as session:
        if change == "expired":
            session.scalars(select(AdminSession)).one().expires_at = datetime.now(UTC) - timedelta(seconds=1)
        else:
            session.scalars(select(AdminUser)).one().is_active = False
    assert admin.get(f"{ADMIN}/me").status_code == 401


def test_signing_in_clears_expired_sessions(admin, database):
    with database.begin() as session:
        session.scalars(select(AdminSession)).one().expires_at = NOW - timedelta(days=1)
    login(admin)
    with database() as session:
        assert session.scalar(select(func.count()).select_from(AdminSession)) == 1


# --- SP-032: access control -----------------------------------------------------------

def admin_routes():
    """Taken from the OpenAPI document, so a new admin route is covered without editing this."""
    return [(method.upper(), path) for path, operations in app.openapi()["paths"].items()
            if path.startswith(ADMIN) for method in operations]


def test_every_admin_route_but_login_needs_a_session(client):
    routes = [r for r in admin_routes() if r != ("POST", f"{ADMIN}/login")]
    assert len(routes) == 7
    for cookies in ({}, {"Cookie": f"{SESSION_COOKIE}=made-up"}):
        for method, path in routes:
            r = client.request(method, path, headers=cookies)
            assert (r.status_code, r.json()) == (401, ENVELOPE_401), (method, path)


@pytest.mark.parametrize("origin", [None, "null", "https://evil.example", "http://localhost:3000.evil.example"])
def test_changes_from_other_sites_are_refused(admin, origin):
    del admin.headers["Origin"]
    headers = {} if origin is None else {"Origin": origin}
    posts = [path for method, path in admin_routes() if method == "POST"]
    assert len(posts) == 3
    for path in posts:
        r = admin.post(path, headers=headers, json={"email": EMAIL, "password": PASSWORD})
        assert (r.status_code, r.json()["error"]["code"]) == (403, "forbidden"), path
    assert admin.get(f"{ADMIN}/me").status_code == 200  # still signed in


def test_admin_answers_are_not_cached(admin):
    assert admin.get(f"{ADMIN}/dashboard").headers["cache-control"] == "no-store"


# --- SP-034 to SP-036: monitoring ------------------------------------------------------

def add_source(session, code="one", **fields):
    row = NewsSource(code=code, name=code.title(), feed_url=f"https://{code}.example/rss", **fields)
    session.add(row)
    session.flush()
    return row


def add_run(session, started_at, status="succeeded", **fields):
    run = IngestionRun(started_at=started_at, status=status, **fields)
    session.add(run)
    session.flush()
    return run


def test_dashboard_on_an_empty_database(admin):
    assert admin.get(f"{ADMIN}/dashboard").json() == {
        "articles_total": 0, "articles_last_24h": 0, "latest_run": None}


def test_dashboard_counts_come_from_the_database(admin, database):
    now = datetime.now(UTC)
    with database.begin() as session:
        one = add_source(session)
        for n, age in enumerate((1, 23, 25)):
            url = f"https://one.example/{n}"
            session.add(Article(source_id=one.id, title="വാർത്ത", original_url=url, normalized_url=url,
                                collected_at=now - timedelta(hours=age)))
        add_run(session, NOW - timedelta(hours=1), articles_found=99)
        latest = add_run(session, NOW, "partial", completed_at=NOW + timedelta(seconds=5), articles_found=7,
                         articles_inserted=4, duplicates_skipped=3, error_count=1)
    assert admin.get(f"{ADMIN}/dashboard").json() == {
        "articles_total": 3, "articles_last_24h": 2,
        "latest_run": {"id": str(latest.id), "status": "partial", "started_at": "2026-12-20T09:00:00Z",
                       "completed_at": "2026-12-20T09:00:05Z", "articles_found": 7, "articles_inserted": 4,
                       "duplicates_skipped": 3, "error_count": 1}}


def test_sources_lists_what_is_configured_with_its_history(admin, database, ingestion_env, tmp_path):  # noqa: F811
    path = tmp_path / "sources.yaml"
    path.write_text("""
sources:
  - {id: seen, name: "മാതൃക", feed_url: "https://seen.example/rss", language: ml}
  - {id: never_run, name: Never, feed_url: "https://never.example/rss", enabled: false}
""", encoding="utf-8")
    ingestion_env(INGESTION_SOURCES_FILE=path)
    with database.begin() as session:
        # The file wins over a stale row, and a source that left the file is not listed.
        add_source(session, "seen", is_enabled=False, last_attempt_at=NOW, last_error="Timed out",
                   last_success_at=NOW - timedelta(hours=1))
        add_source(session, "removed")
    seen, never = admin.get(f"{ADMIN}/sources").json()["items"]
    assert seen == {
        "code": "seen", "name": "മാതൃക", "feed_url": "https://seen.example/rss", "website_url": None,
        "language": "ml", "enabled": True, "last_attempt_at": "2026-12-20T09:00:00Z",
        "last_success_at": "2026-12-20T08:00:00Z", "last_error": "Timed out"}
    assert never["enabled"] is False
    assert never["last_attempt_at"] is never["last_success_at"] is never["last_error"] is None


def test_a_broken_source_file_is_reported_without_details(admin, ingestion_env, tmp_path):  # noqa: F811
    ingestion_env(INGESTION_SOURCES_FILE=tmp_path / "missing.yaml")
    for r in (admin.get(f"{ADMIN}/sources"), admin.post(f"{ADMIN}/ingestion/refresh")):
        assert r.status_code == 500
        assert r.json()["error"]["message"] == "The source configuration is invalid. The API log says why."


def test_run_history_is_paginated_newest_first(admin, database):
    with database.begin() as session:
        ids = [str(add_run(session, NOW + timedelta(minutes=n)).id) for n in range(3)]
    first = admin.get(f"{ADMIN}/ingestion-runs", params={"limit": 2}).json()
    rest = admin.get(f"{ADMIN}/ingestion-runs", params={"limit": 2, "offset": 2}).json()
    assert [r["id"] for r in first["items"] + rest["items"]] == ids[::-1]
    assert (first["has_more"], rest["has_more"], rest["offset"]) == (True, False, 2)


def test_logs_are_paginated_and_can_show_only_errors(admin, database):
    with database.begin() as session:
        one, run = add_source(session), add_run(session, NOW)
        for n, error in enumerate((None, "Timed out", None, "HTTP 500")):
            session.add(IngestionSourceLog(run_id=run.id, source_id=one.id, error_message=error,
                                           status="failed" if error else "succeeded",
                                           attempted_at=NOW + timedelta(minutes=n)))
    url = f"{ADMIN}/ingestion-logs"
    page = admin.get(url, params={"limit": 3}).json()
    assert [i["error_message"] for i in page["items"]] == ["HTTP 500", None, "Timed out"]
    assert page["has_more"] is True
    failed = admin.get(url, params={"status": "failed"}).json()
    assert [i["error_message"] for i in failed["items"]] == ["HTTP 500", "Timed out"]
    assert failed["items"][0]["source"] == {"code": "one", "name": "One"}
    assert failed["items"][0]["run_id"] == str(run.id)


@pytest.mark.parametrize("path", ["ingestion-runs?limit=0", "ingestion-runs?limit=101", "ingestion-logs?offset=-1",
                                  "ingestion-logs?status=nonsense"])
def test_bad_parameters_use_the_envelope(admin, path):
    r = admin.get(f"{ADMIN}/{path}")
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"


# --- SP-037: manual refresh --------------------------------------------------------------

def use(monkeypatch, sources, fetch):
    """Refresh with these sources and a stand-in for the network."""
    monkeypatch.setattr(admin_ingestion, "configured_sources", lambda: sources)
    monkeypatch.setattr(admin_ingestion, "start_background_run",
                        functools.partial(runner.start_background_run, fetch=fetch))


def wait_for_run(client, run_id):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        run = next(r for r in client.get(f"{ADMIN}/ingestion-runs").json()["items"] if r["id"] == run_id)
        if run["status"] != "running":
            return run
        time.sleep(0.02)
    raise AssertionError("the run never finished")


def test_refresh_runs_ingestion_and_the_dashboard_shows_it(admin, monkeypatch):
    good, bad = source("good"), source("bad")
    use(monkeypatch, [good, bad], serve({good.feed_url: "malayalam_rss.xml",
                                         bad.feed_url: FetchError("Timed out")}))
    r = admin.post(f"{ADMIN}/ingestion/refresh")
    assert r.status_code == 202
    run = wait_for_run(admin, r.json()["run_id"])
    assert (run["status"], run["articles_inserted"], run["error_count"]) == ("partial", 3, 1)
    assert admin.get(f"{ADMIN}/dashboard").json()["latest_run"] == run
    errors = admin.get(f"{ADMIN}/ingestion-logs", params={"status": "failed"}).json()["items"]
    assert [(e["source"]["code"], e["error_message"]) for e in errors] == [("bad", "Timed out")]


def test_refresh_during_a_run_answers_with_that_run(admin, database, monkeypatch):
    one, release = source("one"), threading.Event()

    def slow(url, validators=None):
        release.wait(10)
        return FetchResult(b"", "", url, Validators(), not_modified=True)

    use(monkeypatch, [one], slow)
    try:
        started = admin.post(f"{ADMIN}/ingestion/refresh").json()["run_id"]
        second = admin.post(f"{ADMIN}/ingestion/refresh")
    finally:
        release.set()
    assert second.status_code == 409
    assert second.json() == {"error": {"code": "conflict", "message": "An ingestion run is already active."},
                             "active_run_id": started}
    wait_for_run(admin, started)
    with database() as session:
        assert session.scalar(select(func.count()).select_from(IngestionRun)) == 1


def test_refresh_respects_a_run_in_another_process(admin, monkeypatch):
    use(monkeypatch, [source("one")], serve({}))
    lock = RunLock.try_acquire()
    try:
        r = admin.post(f"{ADMIN}/ingestion/refresh")
    finally:
        lock.release()
    assert r.status_code == 409 and r.json()["active_run_id"] is None


def test_refresh_contacts_no_publisher_while_the_real_sources_are_off(admin, monkeypatch):
    fetched = []
    monkeypatch.setattr(admin_ingestion, "start_background_run", functools.partial(
        runner.start_background_run, fetch=lambda url, validators=None: fetched.append(url)))
    run = wait_for_run(admin, admin.post(f"{ADMIN}/ingestion/refresh").json()["run_id"])
    assert (fetched, run["status"], run["articles_found"]) == ([], "succeeded", 0)
