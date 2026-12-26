# Operations guide

How to run SPANDANAM on a Windows PC, change its sources, back it up and find out why a feed failed. Nothing here covers hosting: deployment needs separate approval (SP-050).

It assumes PostgreSQL and Python installed directly on Windows, without Docker, and the repository in `C:\dev\spandanam`. Commands are for PowerShell, and run from that folder unless a step says otherwise. For Linux, macOS or Docker, use the [README](../README.md#local-setup) instead.

## Set up

Do this once. You need [Git](https://git-scm.com/download/win), [Python](https://www.python.org/downloads/windows/) 3.12 or later, [Node.js](https://nodejs.org) 22 or later and [PostgreSQL](https://www.postgresql.org/download/windows/) 16. The PostgreSQL installer asks you to choose a password for its `postgres` account. Keep it, because step 2, restoring a backup and starting over all need it.

1. **Install the app** and write a `.env` file with a random secret:

   ```powershell
   git clone https://github.com/mukthar/spandanam C:\dev\spandanam
   cd C:\dev\spandanam
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -e apps/api
   .\.venv\Scripts\python.exe -m pip install -e apps/ingestion
   if (!(Test-Path .env)) { Copy-Item .env.example .env }
   .\.venv\Scripts\python.exe -c "import secrets,pathlib; p=pathlib.Path('.env'); p.write_text(p.read_text().replace('change-me-to-a-long-random-string', secrets.token_urlsafe(48)))"
   ```

2. **Create the database.** This asks for the `postgres` password, and shows nothing while you type it:

   ```powershell
   $pg = (Get-ChildItem 'C:\Program Files\PostgreSQL\*\bin' | Select-Object -Last 1).FullName
   & "$pg\psql.exe" -h 127.0.0.1 -U postgres -c "CREATE ROLE spandanam LOGIN PASSWORD 'spandanam'" -c "CREATE DATABASE spandanam OWNER spandanam ENCODING 'UTF8' TEMPLATE template0"
   ```

3. **Create the tables:**

   ```powershell
   cd C:\dev\spandanam\apps\api
   ..\..\.venv\Scripts\alembic.exe upgrade head
   ```

4. **Create your admin sign-in.** In the same folder, this asks for an email and a new password of at least 12 characters:

   ```powershell
   ..\..\.venv\Scripts\python.exe -m app.bootstrap_admin
   ```

## Start and stop

Double-click `start.cmd` in `C:\dev\spandanam`, or run it from PowerShell:

```powershell
cd C:\dev\spandanam
.\start.cmd
```

It opens one window that runs the API, the news collector and the website. The first start, and the first after an update, takes a few minutes because it builds the website. When the window says `The site is running`, open <http://localhost:3000> for the news and <http://localhost:3000/admin> to sign in.

- **To stop,** press Ctrl+C in that window. It can take up to a minute if news is being collected.
- **Keep the window open** while you use the site. If one part fails, the others stop too, and the window says why.
- **Only this PC can open the site.** Other devices on your network can't reach it.
- **The database** is a Windows service that starts with the PC, so there is nothing to start.

News is collected at the start and then every 15 minutes, but only while the site is running and the PC is awake.

### Update to new code

Stop the site, then run:

```powershell
cd C:\dev\spandanam
git pull
.\.venv\Scripts\python.exe -m pip install -e apps/api
.\.venv\Scripts\python.exe -m pip install -e apps/ingestion
cd apps\api
..\..\.venv\Scripts\alembic.exe upgrade head
cd ..\..
.\start.cmd
```

### Run one part by itself

This helps when you are changing the code. Use a separate PowerShell window for each part.

| Part | Folder | Command |
| --- | --- | --- |
| API | `apps\api` | `..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000` |
| Collector | `apps\ingestion` | `..\..\.venv\Scripts\python.exe -m spandanam_ingestion.scheduler` |
| Website | `apps\web` | `npm.cmd install`, then `npm.cmd run dev` |

## Settings

All settings are in `.env` in the repository root, and `.env.example` explains each one. Restart the site after changing them. One is not in that file because it is rarely needed: `INGESTION_SOURCES_FILE` is the full path of another source list to use instead of `sources.yaml`.

`NEXT_PUBLIC_API_BASE_URL` is different: the web app reads it from `apps/web/.env.local`, and only while building. `start.cmd` notices a change there and builds again.

## Sources

The list is [`apps/ingestion/config/sources.yaml`](../apps/ingestion/config/sources.yaml).

**Sources are switched on for private use only.** No publisher has given permission, so before anyone else can open the site, get permission or switch the sources off. [RSS sources](rss-sources.md) has the publishers' terms.

To switch one off, set `enabled: false` and restart the site. Its articles stay in the feed. To switch one on:

1. Set `enabled: true` for that source.
2. Restart the site, because the collector reads the list only when it starts.
3. In the admin area, select "Refresh now" and check that the source has a time under "Last success".

Never change a source's `id`, because its articles belong to that id. A mistake in the file stops the site at startup, with a message that lists every problem and the source it is in.

From `apps\ingestion`, `..\..\.venv\Scripts\python.exe -m spandanam_ingestion.check_sources` tries every feed in the list once without saving anything. It also contacts sources that are switched off, so Madhyamam and Oneindia are expected to fail.

## When a feed fails

One failing feed never stops the others, and ingestion tries it again 15 minutes later. A single failure usually needs no action. Look into it when "Last success" is hours old.

1. **Open the admin area** at <http://localhost:3000/admin>. "Sources" shows each source's last attempt, last success and latest error. "Recent errors" shows the history. The latest error disappears after the next success.
2. **Look the error up** in the table below.
3. **Read the log** in `logs\collector.log`, or `logs\api.log` for a run started with "Refresh now". Each start begins new files and keeps the ones before as `collector.previous.log` and `api.previous.log`. Each line is JSON. Lines about one source carry its `source_id`, and lines from one run share a `run_id`.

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

Then run one pass with it from `apps\ingestion`:

```powershell
$env:INGESTION_SOURCES_FILE = "C:\full\path\practice.yaml"
..\..\.venv\Scripts\python.exe -m spandanam_ingestion.runner
Remove-Item Env:INGESTION_SOURCES_FILE
```

The log ends with `Run failed`, and "Recent errors" in the admin area shows `Could not resolve the host name` for the practice source. The next normal run puts the real source list back.

## Other problems

| What you see | Cause and fix |
| --- | --- |
| `Invalid configuration: … (missing)` | That setting isn't in `.env`, or `.env` isn't in the repository root |
| `still the .env.example placeholder` | Set `SESSION_SECRET` to a random value, as in step 1 of [Set up](#set-up) |
| `The database can't be reached`, or <http://127.0.0.1:8000/health> answers 503 | PostgreSQL is not running, or `DATABASE_URL` is wrong. Open Services from the Start menu, and start the service whose name begins with `postgresql` |
| `relation "…" does not exist` in a log | Migrations are missing: from `apps\api`, run `..\..\.venv\Scripts\alembic.exe upgrade head` |
| The site says no news is available | The collector has not run yet, or every source failed or is off. Check the admin area. The README shows how to add sample articles |
| The site shows an error instead of news | The API is not running, or the web app was built with another API address |
| "Load more" fails, or signing in "isn't allowed from this web address" | Open the site as `http://localhost:3000`, or add the address you use to `ALLOWED_ORIGINS` and restart the site |
| "Too many attempts" at sign-in | Wait 15 minutes, or restart the site |
| Forgotten admin password | From `apps\api`: `..\..\.venv\Scripts\python.exe -m app.bootstrap_admin --reset-password` |
| "Refresh now" says a refresh was already running | A scheduled run is active. The page follows that run |
| `Skipped this poll: another run is active` in the log | Normal. A manual refresh was running at that moment |
| `Port 8000 is already in use`, or 3000 | The site is already running in another window. Stop it there with Ctrl+C |
| `SPANDANAM is not set up yet` | The `.venv` folder is missing. Do step 1 of [Set up](#set-up) |

## Back up, restore and start over

These commands use PostgreSQL's own tools. They ask for a password: for the `spandanam` account it is the one in `DATABASE_URL`, which is `spandanam` unless you changed it. For `postgres`, it is the one you chose when you installed PostgreSQL.

### Back up

This saves the whole database to a dated file. The site can stay on:

```powershell
$pg = (Get-ChildItem 'C:\Program Files\PostgreSQL\*\bin' | Select-Object -Last 1).FullName
New-Item -ItemType Directory -Force C:\dev\spandanam-backups | Out-Null
$backup = "C:\dev\spandanam-backups\spandanam-$(Get-Date -Format yyyy-MM-dd-HHmm).dump"
& "$pg\pg_dump.exe" -h 127.0.0.1 -U spandanam -d spandanam -Fc -f $backup
& "$pg\pg_restore.exe" --list $backup | Select-String 'TABLE DATA' | ForEach-Object Line
```

The last line reads the file back. It should list `articles`, `news_sources`, `admin_users` and a few more tables.

Backups are not automatic. Copy the file to another drive now and then, because this folder is lost if the PC's disk fails. It holds the admin account's password hash, so don't share it or put it in the repository. Back up `.env` separately if you have changed it.

### Restore

Stop the site first. This keeps the current database under the name `spandanam_old`, then loads the backup into a new one. Put your own file's name in the first line:

```powershell
$backup = "C:\dev\spandanam-backups\spandanam-2026-12-26-2200.dump"
$pg = (Get-ChildItem 'C:\Program Files\PostgreSQL\*\bin' | Select-Object -Last 1).FullName
& "$pg\psql.exe" -h 127.0.0.1 -U postgres -v ON_ERROR_STOP=1 -c "ALTER DATABASE spandanam RENAME TO spandanam_old" -c "CREATE DATABASE spandanam OWNER spandanam ENCODING 'UTF8' TEMPLATE template0"
& "$pg\pg_restore.exe" -h 127.0.0.1 -U spandanam -d spandanam --exit-on-error $backup
cd C:\dev\spandanam\apps\api
..\..\.venv\Scripts\alembic.exe upgrade head
```

If the first command fails, stop there; nothing has changed. "Being accessed by other users" means the site is still running.

Start the site and check it. **Then delete the old copy for good:**

```powershell
& "$pg\psql.exe" -h 127.0.0.1 -U postgres -c "DROP DATABASE spandanam_old"
```

### Start over

Stop the site, and make a backup if you may want anything back. **This permanently deletes every article, the run history and the admin account:**

```powershell
$pg = (Get-ChildItem 'C:\Program Files\PostgreSQL\*\bin' | Select-Object -Last 1).FullName
& "$pg\psql.exe" -h 127.0.0.1 -U postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE spandanam" -c "CREATE DATABASE spandanam OWNER spandanam ENCODING 'UTF8' TEMPLATE template0"
```

Then do steps 3 and 4 of [Set up](#set-up) again.

## Before you merge a change

Every pull request runs `scripts/check.sh` on GitHub, so you don't need to run it on Windows. To run it yourself, use Linux or WSL with PostgreSQL and Chrome or Chromium installed: `bash scripts/check.sh`. Its tests use ports 8000 and 3000, so stop your own site first. If Chrome isn't found, set `CHROME_PATH` to its program file.
