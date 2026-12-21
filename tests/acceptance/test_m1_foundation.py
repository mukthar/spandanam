"""Acceptance tests for milestone M1 Foundation (backlog SP-001 to SP-007).

Written before any code and reviewed by Mukthar. Paths follow TDD section 4.
Don't edit these to make them pass. If one is wrong, say so in the PR.
"""
import os
import re
import subprocess

from conftest import API, DEAD_DATABASE_URL, INGESTION, PY, ROOT, WEB, Server, free_port, run

FAKE_SECRET = os.environ.get("SESSION_SECRET", "")


# 1. SP-004, SP-006: /health answers and reports the database as reachable.
def test_health_ok_with_database(start_api):
    r = start_api().get("/health")
    assert r.status_code == 200, r.text
    assert r.json()["database"] == "ok"


# 2. SP-004: with the database down, /health says so with a 503 and no stack trace.
def test_health_503_when_database_down(start_api):
    r = start_api(DATABASE_URL=DEAD_DATABASE_URL).get("/health")
    assert r.status_code == 503, r.text
    assert r.json()["database"] != "ok"
    assert "Traceback" not in r.text and 'File "' not in r.text


# 3. SP-007: migrations build an empty database up to head.
def test_alembic_upgrade_head_on_empty_database(fresh_database):
    env = {"DATABASE_URL": fresh_database}
    up = run([PY, "-m", "alembic", "upgrade", "head"], API, env)
    assert up.returncode == 0, up.stdout + up.stderr
    current = run([PY, "-m", "alembic", "current"], API, env)
    assert current.returncode == 0, current.stderr
    assert "(head)" in current.stdout, current.stdout + current.stderr


# 4. SP-005: required settings fail clearly, and secrets never appear in the error.
def test_missing_settings_fail_clearly():
    for missing in ("DATABASE_URL", "SESSION_SECRET"):
        env = {k: v for k, v in os.environ.items() if k != missing}
        p = subprocess.run([PY, "-m", "uvicorn", "app.main:app", "--port", str(free_port())],
                           cwd=API, env=env, capture_output=True, text=True, timeout=30)
        out = p.stdout + p.stderr
        assert p.returncode != 0, f"API started without {missing}"
        assert missing in out, f"error doesn't name {missing}:\n{out[-2000:]}"
        if missing != "SESSION_SECRET":
            assert FAKE_SECRET not in out, "the session secret was printed"


# 5. SP-005: .env.example documents every setting with placeholder values only.
def test_env_example_lists_settings_with_placeholders():
    text = (ROOT / ".env.example").read_text()
    values = dict(
        line.split("=", 1) for line in text.splitlines()
        if line.strip() and not line.startswith("#") and "=" in line
    )
    required = {"DATABASE_URL", "SESSION_SECRET", "ADMIN_BOOTSTRAP_EMAIL",
                "ADMIN_BOOTSTRAP_PASSWORD", "ALLOWED_ORIGINS"}
    assert required <= values.keys(), f"missing from .env.example: {required - values.keys()}"
    for key in ("SESSION_SECRET", "ADMIN_BOOTSTRAP_PASSWORD"):
        assert re.search(r"change|example|placeholder|^$", values[key].strip(), re.I), \
            f"{key} in .env.example must be a placeholder"


# 6. SP-006: ingestion reaches the database through the API's shared settings and engine.
def test_ingestion_shares_database_config():
    ok = run([PY, "-m", "spandanam_ingestion.healthcheck"], INGESTION)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    down = run([PY, "-m", "spandanam_ingestion.healthcheck"], INGESTION,
               {"DATABASE_URL": DEAD_DATABASE_URL})
    assert down.returncode != 0, "healthcheck passed with the database down"
    own_engines = [p for p in (INGESTION / "spandanam_ingestion").rglob("*.py")
                   if "create_engine(" in p.read_text()]
    assert own_engines == [], f"ingestion must reuse the API's engine, not make its own: {own_engines}"


# 7. SP-003: the Next.js app builds (check.sh builds it first) and serves the SPANDANAM shell.
def test_web_serves_spandanam_shell():
    assert (WEB / "package.json").exists(), "apps/web is missing"
    assert (WEB / ".next").exists(), "apps/web was not built; check.sh runs npm run build"
    port = free_port()
    web = Server(["npx", "--no-install", "next", "start", "-p", str(port)], WEB, dict(os.environ), port)
    try:
        r = web.get("/")
        assert r.status_code == 200
        assert "SPANDANAM" in r.text
    finally:
        web.stop()


# SP-002: local PostgreSQL via Docker Compose, with a health check.
def test_compose_defines_postgres_with_healthcheck():
    import yaml
    compose = yaml.safe_load((ROOT / "infrastructure/docker-compose.yml").read_text())
    pg = next(s for s in compose["services"].values() if "postgres" in s.get("image", ""))
    assert "healthcheck" in pg


# SP-001, SP-002: the README tells a developer how to start.
def test_readme_has_setup_steps():
    readme = (ROOT / "README.md").read_text()
    for needle in (".env.example", "docker compose", "alembic upgrade head", "scripts/check.sh"):
        assert needle in readme, f"README doesn't mention {needle}"
