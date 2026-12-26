"""scripts/start_site.py, which start.cmd runs on Windows: one command starts and stops everything."""
import importlib.util
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / "apps/ingestion/tests"))
from ingestion_support import migrated_url  # noqa: E402, F401

SCRIPT = ROOT / "scripts/start_site.py"
spec = importlib.util.spec_from_file_location("start_site", SCRIPT)
start_site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(start_site)


def is_open(host, port):
    with socket.socket() as probe:
        probe.settimeout(2)
        return probe.connect_ex((host, port)) == 0


def other_address():
    """This machine's address on its network, or None if it has none. Sends nothing."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
        except OSError:
            return None
        return probe.getsockname()[0]


@pytest.fixture
def launch(migrated_url, tmp_path):  # noqa: F811
    """Run the script in its own process group, the way a console window does."""
    # check.sh has just installed and built the web app, so don't do it again.
    start_site.INSTALLED.write_text(start_site.fingerprint(start_site.WEB / "package-lock.json"))
    start_site.BUILT.write_text(start_site.web_fingerprint())
    sources = tmp_path / "sources.yaml"
    sources.write_text("sources:\n  - {id: practice, name: Practice, feed_url: 'https://feed.invalid/rss', "
                       "language: ml, enabled: false}\n")
    started = []

    def run(**env):
        output = tmp_path / f"output-{len(started)}.txt"
        with output.open("w") as out:
            process = subprocess.Popen(
                [sys.executable, str(SCRIPT)], stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                start_new_session=True,
                env={**os.environ, "DATABASE_URL": migrated_url, "INGESTION_SOURCES_FILE": str(sources), **env})
        started.append(process)
        return process, output

    yield run
    for process in started:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


def test_one_command_starts_and_stops_everything(launch):
    process, output = launch()
    deadline = time.monotonic() + 60
    while "The site is running." not in output.read_text():
        assert process.poll() is None and time.monotonic() < deadline, output.read_text()
        time.sleep(0.1)
    assert "Building" not in output.read_text()

    assert httpx.get("http://127.0.0.1:8000/health").json()["status"] == "ok"
    assert httpx.get("http://localhost:3000/").status_code == 200
    # The way the admin area reaches the API, with the address the guide says to open.
    assert httpx.get("http://localhost:3000/api/v1/admin/me").status_code == 401
    assert "Polling 0 sources" in (ROOT / "logs/collector.log").read_text()

    # Private use only: other computers on the network must not reach it.
    address = other_address()
    if address:
        assert not is_open(address, 3000) and not is_open(address, 8000)

    second, refusal = launch()
    assert second.wait(30) == 1
    assert "already in use" in refusal.read_text()

    os.killpg(process.pid, signal.SIGINT)
    assert process.wait(30) == 0, output.read_text()
    assert "The site has stopped." in output.read_text()
    assert not is_open("127.0.0.1", 8000) and not is_open("127.0.0.1", 3000)


def test_a_part_that_stops_takes_the_others_down_and_says_why(launch, tmp_path):
    broken = tmp_path / "broken.yaml"
    broken.write_text("sources: nonsense\n")
    process, output = launch(INGESTION_SOURCES_FILE=str(broken))
    assert process.wait(60) == 1
    assert "The collector stopped by itself" in output.read_text()
    assert "broken.yaml" in output.read_text()
    assert not is_open("127.0.0.1", 8000) and not is_open("127.0.0.1", 3000)


def test_an_unreachable_database_is_explained(launch):
    process, output = launch(DATABASE_URL="postgresql+psycopg://spandanam:spandanam@127.0.0.1:9/none")
    assert process.wait(30) == 1
    assert "PostgreSQL service" in output.read_text()


def test_only_real_changes_cause_a_new_build(tmp_path, monkeypatch):
    monkeypatch.setattr(start_site, "ROOT", tmp_path)
    page = tmp_path / "page.tsx"
    page.write_text("one")
    before = start_site.fingerprint(tmp_path)
    (tmp_path / ".next").mkdir()
    (tmp_path / ".next/output.js").write_text("built")
    assert start_site.fingerprint(tmp_path) == before
    page.write_text("two")
    assert start_site.fingerprint(tmp_path) != before
