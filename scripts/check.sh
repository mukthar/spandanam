#!/usr/bin/env bash
# scripts/check.sh: the one command that decides whether a change passes.
# Works on Ubuntu from a fresh clone. Starts its own throwaway PostgreSQL,
# installs what it needs, runs every test suite that exists, and exits
# non-zero if anything fails. CI and the Stop hook both run exactly this.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT=$PWD
step() { printf '\n== %s\n' "$*"; }
fail() { printf 'check.sh: %s\n' "$*" >&2; exit 1; }

WORK=$(mktemp -d /tmp/spandanam-check.XXXXXX)
chmod 755 "$WORK"
PGDATA=""
as_pg() { if [ "$(id -u)" = 0 ]; then runuser -u postgres -- "$@"; else "$@"; fi; }
cleanup() {
  [ -n "$PGDATA" ] && as_pg "$PG_BIN/pg_ctl" -D "$PGDATA" -m immediate stop >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

# --- 1. Throwaway PostgreSQL ------------------------------------------------
# Uses the distro's PostgreSQL binaries (present on GitHub's ubuntu runners and
# on the Claude cloud image), so no Docker daemon is needed.
step "Starting throwaway PostgreSQL"
PG_BIN=$(ls -d /usr/lib/postgresql/*/bin 2>/dev/null | sort -V | tail -n1 || true)
[ -n "$PG_BIN" ] || fail "PostgreSQL is not installed (sudo apt-get install -y postgresql)"
PGDATA=$WORK/pgdata
PGPORT=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
[ "$(id -u)" = 0 ] && chown postgres "$WORK"
as_pg "$PG_BIN/initdb" -D "$PGDATA" -U postgres --auth=trust -E UTF8 --locale=C.UTF-8 >/dev/null
as_pg "$PG_BIN/pg_ctl" -D "$PGDATA" -w -l "$WORK/pg.log" \
  -o "-p $PGPORT -k $WORK -c listen_addresses=127.0.0.1 -c fsync=off" start >/dev/null
psql -q -h 127.0.0.1 -p "$PGPORT" -U postgres -v ON_ERROR_STOP=1 \
  -c "CREATE ROLE spandanam LOGIN PASSWORD 'spandanam'" \
  -c "CREATE DATABASE spandanam_test OWNER spandanam"

# --- 2. Fake configuration ---------------------------------------------------
# Tests only ever see the fake values in tests/fake.env, never a real .env.
set -a
# shellcheck source=../tests/fake.env
. "$ROOT/tests/fake.env"
set +a
export DATABASE_URL="postgresql+psycopg://spandanam:spandanam@127.0.0.1:$PGPORT/spandanam_test"
export PGPORT

# --- 3. Python dependencies ----------------------------------------------------
step "Installing Python dependencies"
command -v uv >/dev/null || python3 -m pip install --quiet --user uv
export PATH="$HOME/.local/bin:$PATH"
[ -x .venv/bin/python ] || uv venv --quiet --python python3 .venv
uv pip install --quiet --python .venv/bin/python -r tests/requirements.txt
for app in apps/api apps/ingestion; do
  if [ -f "$app/pyproject.toml" ]; then
    uv pip install --quiet --python .venv/bin/python -e "$app[test]"
  fi
done

# --- 4. Python tests -----------------------------------------------------------
step "Running Python tests"
suites=(tests)
for t in apps/api/tests apps/ingestion/tests; do [ -d "$t" ] && suites+=("$t"); done
.venv/bin/python -m pytest -q -p no:cacheprovider "${suites[@]}"

# --- 5. Web app ----------------------------------------------------------------
if [ -f apps/web/package.json ]; then
  step "Checking web app"
  ( cd apps/web
    if [ -f package-lock.json ]; then npm ci --no-audit --no-fund --loglevel=error; else npm install --no-audit --no-fund --loglevel=error; fi
    npm run --if-present lint
    npm run --if-present typecheck
    npm test --if-present
    npm run build )
fi

step "All checks passed"
