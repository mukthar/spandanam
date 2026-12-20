"""Helpers for the acceptance tests. They treat the apps as black boxes:
start them the way a developer would and check what comes back."""
import os
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[2]
API = ROOT / "apps/api"
INGESTION = ROOT / "apps/ingestion"
WEB = ROOT / "apps/web"
PY = sys.executable


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for(url, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            return httpx.get(url, timeout=5)
        except httpx.TransportError:
            time.sleep(0.3)
    raise AssertionError(f"{url} did not answer within {timeout}s")


class Server:
    def __init__(self, args, cwd, env, port):
        self.port = port
        self.proc = subprocess.Popen(args, cwd=cwd, env=env, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True)

    def get(self, path):
        if self.proc.poll() is not None:
            raise AssertionError(f"server exited early:\n{self.proc.stdout.read()}")
        return wait_for(f"http://127.0.0.1:{self.port}{path}")

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()


@pytest.fixture
def start_api():
    servers = []

    def start(**env_overrides):
        env = {**os.environ, **env_overrides}
        env = {k: v for k, v in env.items() if v is not None}
        port = free_port()
        s = Server([PY, "-m", "uvicorn", "app.main:app", "--port", str(port)], API, env, port)
        servers.append(s)
        return s

    yield start
    for s in servers:
        s.stop()


@pytest.fixture
def fresh_database():
    """An empty database, created as the local superuser that check.sh set up."""
    name = f"accept_{uuid.uuid4().hex[:8]}"
    admin = f"postgresql://postgres@127.0.0.1:{os.environ['PGPORT']}/postgres"
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{name}" OWNER spandanam')
    url = os.environ["DATABASE_URL"].rsplit("/", 1)[0] + f"/{name}"
    yield url
    with psycopg.connect(admin, autocommit=True) as conn:
        conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def run(args, cwd, env=None, timeout=60):
    return subprocess.run(args, cwd=cwd, env={**os.environ, **(env or {})}, capture_output=True,
                          text=True, timeout=timeout)


# A port nothing listens on, for "database is down" cases.
DEAD_DATABASE_URL = f"postgresql+psycopg://spandanam:spandanam@127.0.0.1:{free_port()}/nope"
