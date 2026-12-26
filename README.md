# SPANDANAM

Malayalam-first RSS news aggregator: headlines from trusted publishers in one latest-first feed, linking back to the original articles.

The requirements are in [`docs/`](docs): the PRD (what), the TDD (how) and the development backlog (SP-001 to SP-050).

## Layout

```
apps/web/          Next.js (TypeScript, Tailwind CSS, shadcn/ui): public feed and admin UI
apps/api/          FastAPI: settings, database engine, Alembic migrations, /health, /api/v1
apps/ingestion/    Python ingestion worker; reuses the API's settings, engine and models
packages/          TypeScript types for the API's responses, used by the web app
infrastructure/    docker-compose.yml for local PostgreSQL
documentation/     runbooks and notes
scripts/           check.sh (every check) and start_site.py (runs the whole site, through start.cmd)
tests/             acceptance and repository tests, plus fake test settings
```

## Local setup

**On a Windows PC without Docker,** follow the [operations guide](documentation/operations.md#set-up) instead. Its `start.cmd` runs the API, ingestion and the website together.

For these steps you need Docker, Python 3.12+, [uv](https://docs.astral.sh/uv/) and Node.js 22. Commands run from the repository root unless a step says otherwise.

1. **Configuration.** Copy `.env.example` to `.env` and set a random `SESSION_SECRET` (at least 32 characters). `.env` is git-ignored; never commit it. The API, ingestion and Alembic all read it from the repository root.

   ```bash
   cp .env.example .env
   python -c "import secrets; print(secrets.token_urlsafe(48))"   # paste into SESSION_SECRET
   ```

2. **PostgreSQL.** Start the local database with docker compose and wait until it reports `healthy`:

   ```bash
   docker compose -f infrastructure/docker-compose.yml up -d
   docker compose -f infrastructure/docker-compose.yml ps
   ```

3. **Python dependencies** (one virtual environment for the API and ingestion; install the API first because ingestion imports it):

   ```bash
   uv venv .venv
   uv pip install --python .venv/bin/python -e "apps/api[test]"
   uv pip install --python .venv/bin/python -e "apps/ingestion[test]"
   ```

4. **Migrations.** Build the schema with `alembic upgrade head`, then check where the database is:

   ```bash
   cd apps/api
   ../../.venv/bin/alembic upgrade head
   ../../.venv/bin/alembic current      # prints the revision, e.g. "0004 (head)"
   ```

   `alembic current` showing `(head)` means the database is up to date. `alembic history` lists every revision. Add a migration with `alembic revision --autogenerate -m "describe the change"` after changing models in `apps/api/app/models/`, and review the generated file before committing it.

   **First administrator.** Create the account for the admin area once, from `apps/api`. The command asks for an email and a password of at least 12 characters, and stores only the password's Argon2id hash:

   ```bash
   ../../.venv/bin/python -m app.bootstrap_admin
   ../../.venv/bin/python -m app.bootstrap_admin --reset-password   # if it is ever forgotten
   ```

   To run it without questions, set `ADMIN_BOOTSTRAP_EMAIL` and `ADMIN_BOOTSTRAP_PASSWORD` for that one command. A second first administrator is refused.

5. **API** (from `apps/api`):

   ```bash
   ../../.venv/bin/uvicorn app.main:app --reload --port 8000
   curl http://127.0.0.1:8000/health    # {"status":"ok","database":"ok"}
   ```

   `/health` returns 503 when the database is unreachable. Versioned routes live under `/api/v1`, and `http://127.0.0.1:8000/docs` lists them with their responses. The public feed is `GET /api/v1/articles?limit=30&offset=0`, newest first. `GET /api/v1/stories` is the same news with each story once, and `GET /api/v1/stories/top` lists what most publishers cover; the site uses these two. Every error looks like `{"error": {"code": "...", "message": "..."}}`. If a required setting is missing, the API refuses to start and names it.

   The admin routes are under `/api/v1/admin`. All of them except `login` need the session cookie that signing in sets, which lasts 12 hours, and every `POST` needs an `Origin` header listed in `ALLOWED_ORIGINS`. Changing `SESSION_SECRET` signs everyone out. After 10 failed sign-ins for one email, that email has to wait up to 15 minutes; the count is kept in the API's memory, so run a single API process.

6. **Ingestion** (from `apps/ingestion`). The scheduler polls every enabled source at startup and then every 15 minutes, until you press Ctrl+C:

   ```bash
   ../../.venv/bin/python -m spandanam_ingestion.scheduler
   ```

   Other commands:

   ```bash
   ../../.venv/bin/python -m spandanam_ingestion.runner          # one pass, then exit
   ../../.venv/bin/python -m spandanam_ingestion.check_sources   # try each feed; no database writes
   ../../.venv/bin/python -m spandanam_ingestion.healthcheck     # can it reach the database?
   ```

   Publishers are listed in [`apps/ingestion/config/sources.yaml`](apps/ingestion/config/sources.yaml); restart ingestion after changing it. Feeds that are `enabled: false` are listed but not polled. Feeds are switched on for private use only: no publisher has given permission for a public site. [`documentation/rss-sources.md`](documentation/rss-sources.md) records how each feed was checked and what its publisher's terms say.

   Only one run happens at a time, even across processes. Every run is a row in `ingestion_runs`, and every source's outcome is a row in `ingestion_source_logs`:

   ```sql
   SELECT s.code, l.status, l.articles_found, l.articles_inserted, l.error_message
   FROM ingestion_source_logs l JOIN news_sources s ON s.id = l.source_id
   ORDER BY l.attempted_at DESC LIMIT 20;
   ```

   **Sample articles.** To look at the site without contacting any publisher, don't start ingestion. This adds 77 invented articles without fetching anything, and `--clear` removes them again:

   ```bash
   ../../.venv/bin/python -m spandanam_ingestion.sample_articles
   ../../.venv/bin/python -m spandanam_ingestion.sample_articles --clear
   ```

7. **Web** (from `apps/web`, with the API running):

   ```bash
   npm install
   npm run dev          # http://localhost:3000
   ```

   `npm run build` then `npm start` serves the production build. Both listen on this computer only. `npm test` runs the component tests.

   The admin area is at `http://localhost:3000/admin`: article totals, the state of each source, recent runs and errors, and a "Refresh now" button that starts a run straight away. The refresh fetches only the sources enabled in `sources.yaml`.

   The web app looks for the API at `http://127.0.0.1:8000`. To use another address, set `NEXT_PUBLIC_API_BASE_URL` in `apps/web/.env.local` before building, and add the web app's own address to the API's `ALLOWED_ORIGINS`. Open the site as `localhost`, not `127.0.0.1`, or the browser blocks "load more" and admin sign-in is refused.

Running it day to day on Windows, backing it up, changing sources and finding out why a feed failed are in the [operations guide](documentation/operations.md). What still blocks the release is in the [MVP acceptance checklist](documentation/mvp-acceptance-checklist.md).

## Checks

```bash
bash scripts/check.sh
```

This is the same command CI runs. It starts its own throwaway PostgreSQL (no Docker needed), installs dependencies, lints, type-checks, tests and builds the web app, then runs every Python test suite. The last one, `tests/e2e`, takes fixture feeds through ingestion, the database, the API and the site in a real browser. It uses only the fake values in `tests/fake.env`, never your `.env`. It needs Linux or WSL with PostgreSQL and Chrome or Chromium installed, and ports 8000 and 3000 free: the web app is built to find the API on 8000, and `start_site.py` is tested on both.
