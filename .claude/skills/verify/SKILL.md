---
name: verify
description: Run SPANDANAM for real (Postgres, migrations, API, ingestion on fixture feeds, web) and check it end to end. Use before saying a feature works, beyond what scripts/check.sh proves.
---

# Verify SPANDANAM by running it

`scripts/check.sh` proves the tests pass. This skill proves the app works when a person uses it. Skip any step whose app doesn't exist yet, and say which steps you skipped.

Never use a real `.env`, real publisher feeds or anything outside this machine. Use the fake values in `tests/fake.env` and the fixture feeds under `apps/ingestion/tests/fixtures/`.

## 1. Start a throwaway database

```bash
export V=$(mktemp -d /tmp/spandanam-verify.XXXXXX); chmod 755 $V
PG=$(ls -d /usr/lib/postgresql/*/bin | sort -V | tail -n1)
AS=""; [ "$(id -u)" = 0 ] && { chown postgres $V; AS="runuser -u postgres --"; }
$AS $PG/initdb -D $V/pg -U postgres --auth=trust -E UTF8 --locale=C.UTF-8 >/dev/null
$AS $PG/pg_ctl -D $V/pg -w -l $V/pg.log -o "-p 55432 -k $V -c listen_addresses=127.0.0.1" start
psql -h 127.0.0.1 -p 55432 -U postgres -c "CREATE ROLE spandanam LOGIN PASSWORD 'spandanam'" -c "CREATE DATABASE spandanam OWNER spandanam"
set -a; . tests/fake.env; set +a
export DATABASE_URL=postgresql+psycopg://spandanam:spandanam@127.0.0.1:55432/spandanam
```
Run `bash scripts/check.sh` once first if `.venv` doesn't exist yet, because it installs the dependencies.

## 2. Migrate and start the API

```bash
(cd apps/api && ../../.venv/bin/alembic upgrade head && ../../.venv/bin/alembic current)
(cd apps/api && ../../.venv/bin/uvicorn app.main:app --port 8000 > $V/api.log 2>&1 &)
sleep 3; curl -sS -i http://127.0.0.1:8000/health
```
Expect `200` and a body that says the database is reachable.

## 3. Ingest fixture feeds

Serve the fixtures locally and point a temporary `sources.yaml` at them, then run one ingestion pass through the same entry point the scheduler uses (see `apps/ingestion/spandanam_ingestion/runner.py`). The SSRF guard blocks loopback addresses, so use the test or dev override the code provides for fixtures. If there isn't one, report that and stop here, rather than weakening the guard.

Then check the results:
```bash
curl -sS 'http://127.0.0.1:8000/api/v1/articles?limit=5' | python3 -m json.tool
```
Expect the items to be newest first, with Malayalam titles intact and `has_more` set. Run the ingestion again and confirm the article count doesn't change, which proves deduplication.

## 4. Web

```bash
(cd apps/web && NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run dev -- -p 3000 > $V/web.log 2>&1 &)
```
Take a screenshot of `http://127.0.0.1:3000` and `/admin/login` with Playwright (Chromium is preinstalled; `require('playwright')` works). Look at it. Check that the Malayalam renders, links open in a new tab with `rel="noopener noreferrer"`, and the loading, empty and error states exist.

## 5. Report and clean up

Report what you ran, what you saw (status codes, counts, screenshot paths) and what you skipped. Then stop only the processes you started and remove the folder:
```bash
pkill -f "uvicorn app.main:app --port 8000"; pkill -f "next dev -p 3000"
$AS $PG/pg_ctl -D $V/pg -m immediate stop; rm -rf $V
```
