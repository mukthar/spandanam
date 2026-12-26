"""Starts the whole site in one window: the API, the news collector and the website.

On Windows, double-click start.cmd in the repository root, or run it from PowerShell:

    .\\start.cmd

Ctrl+C stops all three. Each one writes its own file in logs/. Everything listens on this computer
only. PostgreSQL has to be running already; its Windows installer makes that automatic.
"""
import hashlib
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API, INGESTION, WEB = ROOT / "apps/api", ROOT / "apps/ingestion", ROOT / "apps/web"
LOGS = ROOT / "logs"
HOST, API_PORT, WEB_PORT = "127.0.0.1", 8000, 3000
SITE = f"http://localhost:{WEB_PORT}"  # sign-in is refused on 127.0.0.1
NEXT = WEB / "node_modules/next/dist/bin/next"

# Each marker holds a fingerprint of what was last installed or built.
INSTALLED = WEB / "node_modules/.spandanam-installed"
BUILT = WEB / ".next/spandanam-built"

START_SECONDS = 60
STOP_SECONDS = 45  # the collector finishes the source it is reading, which can take 30 seconds


class CannotStart(Exception):
    """The message tells the person what to do."""


def fingerprint(*paths: Path) -> str:
    """Changes whenever a file below `paths` is added, removed or edited."""
    skipped = {"node_modules", ".next", "tests", "next-env.d.ts"}
    digest = hashlib.sha256()
    for path in paths:
        for folder, folders, files in os.walk(path):
            folders[:] = sorted(set(folders) - skipped)
            for file in sorted(set(files) - skipped):
                if not file.endswith(".tsbuildinfo"):
                    _add(digest, Path(folder, file))
        if path.is_file():
            _add(digest, path)
    return digest.hexdigest()


def _add(digest, file: Path) -> None:
    content = file.read_bytes()
    digest.update(f"{file.relative_to(ROOT).as_posix()}\0{len(content)}\0".encode() + content)


def web_fingerprint() -> str:
    # The API's address is built into the website, so a new address needs a new build too.
    address = os.environ.get("NEXT_PUBLIC_API_BASE_URL", "")
    return fingerprint(WEB, ROOT / "packages") + address


def is_current(marker: Path, wanted: str) -> bool:
    return marker.is_file() and marker.read_text(encoding="utf-8") == wanted


def find(program: str) -> str:
    # Windows has two files for npm, and only npm.cmd can be started from here.
    found = shutil.which("npm.cmd" if program == "npm" and os.name == "nt" else program)
    if not found:
        raise CannotStart(f"{program} was not found. Install Node.js, then open a new window and try again.")
    return found


def prepare_website() -> None:
    """Install and build only when something changed, such as after `git pull`."""
    wanted = fingerprint(WEB / "package-lock.json")
    if not NEXT.is_file() or not is_current(INSTALLED, wanted):
        print("Installing the website's packages. This can take a few minutes.")
        # "ci" installs exactly what package-lock.json lists and never edits that file.
        if subprocess.run([find("npm"), "ci", "--no-audit", "--no-fund"], cwd=WEB).returncode:
            raise CannotStart("The website's packages could not be installed. The reason is above.")
        INSTALLED.write_text(wanted, encoding="utf-8")
    if not is_current(BUILT, web_fingerprint()):
        print("Building the website. This can take a few minutes.")
        if subprocess.run([find("node"), str(NEXT), "build"], cwd=WEB).returncode:
            raise CannotStart("The website could not be built. The reason is above.")
        # Taken afterwards, because Next.js may tidy its own settings files while building.
        BUILT.write_text(web_fingerprint(), encoding="utf-8")


def check_ports() -> None:
    for port in (API_PORT, WEB_PORT):
        with socket.socket() as probe:
            probe.settimeout(2)
            if probe.connect_ex((HOST, port)) == 0:
                raise CannotStart(f"Port {port} is already in use. The site may be running in another window: "
                                  "stop it there with Ctrl+C, then try again.")


def check_database() -> None:
    check = subprocess.run([sys.executable, "-m", "spandanam_ingestion.healthcheck"], cwd=INGESTION,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check.returncode == 1:
        raise CannotStart("The database can't be reached. Check that the PostgreSQL service is running, "
                          "and that DATABASE_URL in .env is right.")
    if check.returncode:
        raise CannotStart(check.stderr.strip())


def start(name: str, args: list[str], cwd: Path) -> subprocess.Popen:
    log = LOGS / f"{name}.log"
    if log.exists():
        log.replace(LOGS / f"{name}.previous.log")
    with log.open("wb") as out:
        return subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)


def check_running(running: dict[str, subprocess.Popen]) -> None:
    for name, process in running.items():
        if process.poll() is not None:
            lines = (LOGS / f"{name}.log").read_text(encoding="utf-8", errors="replace").splitlines()
            raise CannotStart("\n".join([f"The {name} stopped by itself. The end of logs/{name}.log says:", "",
                                         *lines[-15:]]))


def wait_for(url: str, name: str, running: dict[str, subprocess.Popen]) -> None:
    deadline = time.monotonic() + START_SECONDS
    # Straight to this computer, even where Windows is set to use a proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    while time.monotonic() < deadline:
        check_running(running)
        try:
            with opener.open(url, timeout=5):
                return
        except urllib.error.HTTPError as answer:
            answer.close()  # it is running, but not ready
        except OSError:
            pass
        time.sleep(0.2)
    raise CannotStart(f"The {name} did not answer within {START_SECONDS} seconds. See logs/{name}.log.")


def stop(running: dict[str, subprocess.Popen]) -> None:
    """Wait for programs that Ctrl+C has already reached, then end any that are left."""
    deadline = time.monotonic() + STOP_SECONDS
    try:
        for process in running.values():
            process.wait(max(0, deadline - time.monotonic()))
    except (subprocess.TimeoutExpired, KeyboardInterrupt):  # too slow, or Ctrl+C again
        end(running)


def end(running: dict[str, subprocess.Popen]) -> None:
    for process in running.values():
        if process.poll() is None:
            process.terminate()
    for process in running.values():
        try:
            process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()


def run() -> None:
    os.environ["PYTHONUTF8"] = "1"  # Windows would otherwise fail to write Malayalam to a log file
    LOGS.mkdir(exist_ok=True)
    check_ports()
    check_database()
    prepare_website()

    running: dict[str, subprocess.Popen] = {}
    try:
        print("Starting the site...")
        running["api"] = start("api", [sys.executable, "-m", "uvicorn", "app.main:app", "--host", HOST,
                                       "--port", str(API_PORT)], API)
        wait_for(f"http://{HOST}:{API_PORT}/health", "api", running)
        running["collector"] = start("collector", [sys.executable, "-m", "spandanam_ingestion.scheduler"], INGESTION)
        running["website"] = start("website", [find("node"), str(NEXT), "start", "--hostname", HOST,
                                               "--port", str(WEB_PORT)], WEB)
        wait_for(f"http://{HOST}:{WEB_PORT}/admin/login", "website", running)
        print(f"\nThe site is running.\n\n  News:   {SITE}\n  Admin:  {SITE}/admin\n  Logs:   {LOGS}\n\n"
              "Keep this window open. Press Ctrl+C here to stop the site.", flush=True)
        while True:
            check_running(running)
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping. This can take up to a minute if news is being collected.", flush=True)
        stop(running)
        print("The site has stopped.")
    except BaseException:
        end(running)
        raise


def main() -> int:
    try:
        run()
    except KeyboardInterrupt:  # before anything was started
        return 0
    except CannotStart as problem:
        print(f"\nThe site is not running.\n\n{problem}", file=sys.stderr, flush=True)
        if sys.stdin and sys.stdin.isatty():
            # start.cmd gives this program its own window, which closes when it ends.
            try:
                input("\nPress Enter to close.")
            except (EOFError, KeyboardInterrupt):
                pass
        return 1
    return 0


if __name__ == "__main__":
    # A second Ctrl+C or a closing window must still reach Python's normal handling.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    sys.exit(main())
