# Operations guide

How to run SPANDANAM on your own computer, change its sources and find out why a feed failed. Do the [local setup in the README](../README.md#local-setup) first. Nothing here covers hosting: deployment needs separate approval (SP-050).

Commands are written for Linux, macOS and WSL. In Windows PowerShell, write `..\..\.venv\Scripts\` instead of `../../.venv/bin/`; everything else is the same.

## Start and stop

Start the database first, then each program in its own terminal.

| What | Folder | Command | Working when |
| --- | --- | --- | --- |
| Database | repository root | `docker compose -f infrastructure/docker-compose.yml up -d` | `docker compose -f infrastructure/docker-compose.yml ps` says `healthy` |
| API | `apps/api` | `../../.venv/bin/uvicorn app.main:app --port 8000` | <http://127.0.0.1:8000/health> shows `"status":"ok"` |
| Ingestion | `apps/ingestion` | `../../.venv/bin/python -m spandanam_ingestion.scheduler` | its log says `Polling … sources every 15 minutes` |
| Web | `apps/web` | `npm run build`, then `npm start` | <http://localhost:3000> shows the feed |

Ctrl+C stops a program. Ingestion finishes the source it is working on first. `docker compose -f infrastructure/docker-compose.yml stop` stops the database and keeps its data.

The site keeps working while ingestion is stopped; it just gets no new articles.

**After pulling new code**, stop the programs, then run this from the repository root before you start them again:

```bash
uv pip install --python .venv/bin/python -e "apps/api[test]"
uv pip install --python .venv/bin/python -e "apps/ingestion[test]"
cd apps/api && ../../.venv/bin/alembic upgrade head
cd ../web && npm install && npm run build
```

## Settings

All settings are in `.env` in the repository root, and `.env.example` explains each one. Restart a program after changing its settings. One is not in that file because it is rarely needed: `INGESTION_SOURCES_FILE` is the full path of another source list to use instead of `sources.yaml`.

`NEXT_PUBLIC_API_BASE_URL` is different: the web app reads it from `apps/web/.env.local`, and only while building, so run `npm run build` after changing it.

## Sources

The list is [`apps/ingestion/config/sources.yaml`](../apps/ingestion/config/sources.yaml).

**Sources are switched on for private use only.** No publisher has given permission, so before anyone else can open the site, get permission or switch the sources off. [RSS sources](rss-sources.md) has the publishers' terms.

To switch one off, set `enabled: false` and restart ingestion. Its articles stay in the feed. To switch one on:

1. Set `enabled: true` for that source.
2. Restart ingestion, which reads the list only when it starts. The API reads it afresh every time.
3. In the admin area, select "Refresh now" and check that the source has a time under "Last success".

Never change a source's `id`, because its articles belong to that id. A mistake in the file stops ingestion at startup, with a message that lists every problem and the source it is in.

`python -m spandanam_ingestion.check_sources` tries every feed in the list once without saving anything. It also contacts sources that are switched off, so Madhyamam and Oneindia are expected to fail.

## When a feed fails

One failing feed never stops the others, and ingestion tries it again 15 minutes later. A single failure usually needs no action. Look into it when "Last success" is hours old.

1. **Open the admin area** at <http://localhost:3000/admin>. "Sources" shows each source's last attempt, last success and latest error. "Recent errors" shows the history. The latest error disappears after the next success.
2. **Look the error up** in the table below.
3. **Read the log** in the terminal where ingestion runs, or the API's for a run started with "Refresh now". Each line is JSON. Lines about one source carry its `source_id`, and lines from one run share a `run_id`.

| Error | What it means | What to do |
| --- | --- | --- |
| `Timed out` | No complete answer within 30 seconds | Wait for the next polls. If it lasts, open the feed address in a browser |
| `Could not resolve the host name` | The address doesn't exist, or this computer is offline | Check your connection, then the address in `sources.yaml` |
| `Connection failed (…)` | The server refused or dropped the connection | Open the feed in a browser |
| `The server's certificate could not be verified` | The publisher's certificate is wrong or expired, or this computer doesn't know its issuer yet | Open the feed address in Edge once, which lets Windows fetch a missing issuer, and try again. If Edge warns too, it is the publisher's to fix |
| `HTTP 404`, `HTTP 410` | The feed has moved or ended | Find the new address on the publisher's site |
| `HTTP 401`, `HTTP 403` | The publisher refuses automated readers | Switch the source off and ask the publisher. Don't work around it |
| `HTTP 429` | The publisher finds the polling too frequent | Switch the source off and ask the publisher what is acceptable |
| `HTTP 5…` | The publisher's server has a problem | Wait |
| `Blocked URL: …` | The address, or one it redirects to, is not an ordinary public web address | Correct the address. Don't weaken this check: it stops a feed from reaching your own network |
| `More than 5 redirects`, `Redirect without a destination` | The publisher's redirects are broken | Use the final address directly |
| `Unexpected content type: …`, `Not an RSS or Atom feed` | The address returns something else, often a web page | Find the feed's real address |
| `Feed is empty`, `Feed is incomplete`, `Feed is malformed`, `Feed could not be parsed (…)` | The feed arrived broken | Wait. If it lasts, tell the publisher |
| `Response is larger than 5 MB` | The feed is too big to accept | Look for a smaller feed from the same publisher |
| `No entry has a usable headline and link` | The feed has entries, but none can be shown | Open the feed and look at its entries |
| `Database error (…)` | The articles could not be saved | Not the publisher's fault. Read the log, and check that migrations have been run |
| `Internal error (…)` | A bug in SPANDANAM | Read the log's `exception` text and report it |

A run's result is `succeeded` (every source worked), `partial` (some failed), `failed` (all failed, or the run itself broke) or `aborted` (it was stopped, or its program ended; the next run records this).

### Try it safely

This causes a real failure without contacting any publisher, because addresses ending in `.invalid` never exist. Save this as `practice.yaml` anywhere outside the repository:

```yaml
sources:
  - id: practice
    name: Practice source
    feed_url: https://feed.invalid/rss
```

Then, from `apps/ingestion`, run one pass with it:

```bash
INGESTION_SOURCES_FILE=/full/path/practice.yaml ../../.venv/bin/python -m spandanam_ingestion.runner
```

In PowerShell:

```powershell
$env:INGESTION_SOURCES_FILE = "C:\full\path\practice.yaml"
..\..\.venv\Scripts\python -m spandanam_ingestion.runner
Remove-Item Env:INGESTION_SOURCES_FILE
```

The log ends with `Run failed`, and "Recent errors" in the admin area shows `Could not resolve the host name` for the practice source. The next normal run puts the real source list back.

## Other problems

| What you see | Cause and fix |
| --- | --- |
| `Invalid configuration: … (missing)` | That setting isn't in `.env`, or `.env` isn't in the repository root |
| `still the .env.example placeholder` | Set `SESSION_SECRET` to a random value, as in step 1 of the setup |
| `/health` answers 503, or `database unreachable` | The database is not running, or `DATABASE_URL` is wrong. Test it from `apps/ingestion` with `../../.venv/bin/python -m spandanam_ingestion.healthcheck` |
| `relation "…" does not exist` in a log | Migrations are missing: run `alembic upgrade head` from `apps/api` |
| The site says no news is available | Ingestion has not run yet, or every source failed or is off. Check the admin area. The README shows how to add sample articles |
| The site shows an error instead of news | The API is not running, or the web app was built with another API address |
| "Load more" fails, or signing in "isn't allowed from this web address" | Open the site as `http://localhost:3000`, or add the address you use to `ALLOWED_ORIGINS` and restart the API |
| "Too many attempts" at sign-in | Wait 15 minutes, or restart the API |
| Forgotten admin password | From `apps/api`: `../../.venv/bin/python -m app.bootstrap_admin --reset-password` |
| "Refresh now" says a refresh was already running | A scheduled run is active. The page follows that run |
| `Skipped this poll: another run is active` in the log | Normal. A manual refresh was running at that moment |
| Port 5432, 8000 or 3000 is in use | Another copy is still running. Stop it |

## Back up and start over

From the repository root, this saves the whole database to `backup.sql`. The file holds the admin account's password hash, so don't commit or share it:

```bash
docker compose -f infrastructure/docker-compose.yml exec -T postgres pg_dump -U spandanam -f /tmp/backup.sql spandanam
docker compose -f infrastructure/docker-compose.yml cp postgres:/tmp/backup.sql backup.sql
```

To start with an empty database, run the next command. **It permanently deletes every article, the run history and the admin account.** Afterwards, repeat the setup from step 2.

```bash
docker compose -f infrastructure/docker-compose.yml down -v
```

## Before you merge a change

Run `bash scripts/check.sh` (Linux or WSL). It needs PostgreSQL and Chrome or Chromium installed. The browser tests use port 8000, so stop your own API first. If Chrome isn't found, set `CHROME_PATH` to its program file.
