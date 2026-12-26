"""Fixture feeds through the running system: ingestion, PostgreSQL, the API and the web app in a
real browser (SP-045, SP-047; TDD section 14, "Integration").

Every program runs as its own process, started the way the operations guide says. The feeds come
from a web server on this machine, and the browser may only reach this machine.
"""
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import httpx
import pytest
import yaml
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
API, INGESTION, WEB = ROOT / "apps/api", ROOT / "apps/ingestion", ROOT / "apps/web"
sys.path.append(str(INGESTION / "tests"))
from ingestion_support import fixture_bytes, migrated_url  # noqa: E402, F401

# The web app has the API's address built in, so the API has to run exactly there.
API_URL = os.environ["NEXT_PUBLIC_API_BASE_URL"]
OLDER_STORIES = 35  # more than one page of the public feed
LONG_WORD = "നെടുമ്പാശ്ശേരി" * 12
SHOW, HIDE, MORE = "വിവരണം കാണുക", "വിവരണം മറയ്ക്കുക", "കൂടുതൽ വാർത്തകൾ"


def older_stories() -> bytes:
    items = "".join(
        f"<item><title>പഴയ വാർത്ത {n} {LONG_WORD if n == 0 else ''}</title>"
        f"<link>https://archive.example/{n}</link>"
        f"<pubDate>Thu, 17 Dec 2026 10:{59 - n:02}:00 +0000</pubDate></item>" for n in range(OLDER_STORIES))
    return f'<rss version="2.0"><channel><title>t</title>{items}</channel></rss>'.encode()


def new_story() -> bytes:
    return ('<rss version="2.0"><channel><title>t</title><item><title>ഇപ്പോൾ കിട്ടിയ വാർത്ത</title>'
            "<link>https://archive.example/new</link></item></channel></rss>").encode()


def find_browser() -> str:
    for candidate in (os.environ.get("CHROME_PATH"), "/opt/pw-browsers/chromium", "google-chrome", "chromium",
                      "chromium-browser"):
        found = candidate and shutil.which(candidate)
        if found:
            return found
    pytest.fail("The browser tests need Chrome or Chromium. Install one, or set CHROME_PATH to its program file.")


@pytest.fixture(scope="module")
def feeds():
    """A publisher on this machine: path -> feed. Any other path answers 404."""
    pages = {"/malayalam": fixture_bytes("malayalam_rss.xml"), "/hostile": fixture_bytes("hostile_rss.xml"),
             "/older": older_stories()}

    class Publisher(BaseHTTPRequestHandler):
        def do_GET(self):
            body = pages.get(self.path)
            self.send_response(200 if body else 404)
            self.send_header("Content-Type", "application/rss+xml")
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Publisher)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield SimpleNamespace(pages=pages, url=f"http://127.0.0.1:{server.server_port}")
    server.shutdown()


@pytest.fixture(scope="module")
def system(migrated_url, feeds, tmp_path_factory):  # noqa: F811
    """One finished ingestion run, with the API and the web app running on top of it."""
    folder = tmp_path_factory.mktemp("e2e")
    sources = folder / "sources.yaml"
    sources.write_text(yaml.safe_dump({"sources": [
        {"id": name, "name": f"Publisher {name}", "feed_url": f"{feeds.url}/{name}", "language": "ml"}
        for name in ("malayalam", "missing", "hostile", "older")]}))
    api = urlsplit(API_URL)
    with socket.socket() as probe:
        if probe.connect_ex((api.hostname, api.port)) == 0:
            pytest.fail(f"Something already runs on port {api.port}. Stop your own API, then run the tests again.")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        site = f"http://localhost:{probe.getsockname()[1]}"
    env = {**os.environ, "DATABASE_URL": migrated_url, "ALLOWED_ORIGINS": site,
           "INGESTION_SOURCES_FILE": str(sources), "INGESTION_ALLOW_LOOPBACK": "true"}

    def once(module, cwd):
        return subprocess.run([sys.executable, "-m", module], cwd=cwd, env=env, capture_output=True, text=True,
                              timeout=60)

    ingested = once("spandanam_ingestion.runner", INGESTION)
    assert ingested.returncode == 0, ingested.stderr
    bootstrapped = once("app.bootstrap_admin", API)
    assert bootstrapped.returncode == 0, bootstrapped.stderr

    running = []

    def start(name, args, cwd, url):
        log = folder / f"{name}.log"
        with log.open("w") as out:
            process = subprocess.Popen(args, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT)
        running.append(process)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and process.poll() is None:
            try:
                httpx.get(url, timeout=5)
                return
            except httpx.TransportError:
                time.sleep(0.1)
        pytest.fail(f"The {name} did not start:\n{log.read_text()}")

    try:
        start("api", [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(api.port)], API,
              f"{API_URL}/health")
        start("web", ["node", "node_modules/next/dist/bin/next", "start", "-p", site.rsplit(":", 1)[1]], WEB,
              f"{site}/admin/login")
        yield SimpleNamespace(site=site)
    finally:
        for process in running:
            process.terminate()
        for process in running:
            process.wait(10)


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        chrome = playwright.chromium.launch(executable_path=find_browser())
        yield chrome
        chrome.close()


@pytest.fixture
def open_page(browser, system):
    """Open a path in a clean profile. Publisher pages are stubs, and page errors fail the test."""
    contexts, errors, outside = [], [], []

    def route(route):
        host = urlsplit(route.request.url).hostname
        if host in ("localhost", "127.0.0.1"):
            route.continue_()
        elif host.endswith(".example"):
            route.fulfill(body="the publisher's own page", content_type="text/plain")
        else:
            outside.append(route.request.url)
            route.abort()

    def open_path(path, **options):
        context = browser.new_context(**options)
        contexts.append(context)
        context.route("**/*", route)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(system.site + path)
        return page

    yield open_path
    for context in contexts:
        context.close()
    assert errors == []
    assert outside == [], "the site must not load anything from other hosts"


def articles(offset=0):
    answer = httpx.get(f"{API_URL}/api/v1/articles", params={"limit": 100, "offset": offset})
    assert answer.status_code == 200, answer.text
    return answer.json()["items"]


def headlines(page):
    # The link also holds a note for screen readers, after the headline itself.
    return page.locator("article h2 a").evaluate_all("links => links.map(link => link.firstChild.textContent)")


def test_fixture_feeds_become_visible_articles(system, open_page):
    stored = articles()
    # Malayalam 3 (a duplicate and an unusable link left out), hostile 3 (likewise), older 35.
    # The publisher that answers 404 stops none of them.
    assert len(stored) == 3 + 3 + OLDER_STORIES
    times = [a["published_at"] or a["collected_at"] for a in stored]
    assert times == sorted(times, reverse=True)

    page = open_page("/")
    expect(page.locator("article")).to_have_count(30)
    page.get_by_role("button", name=MORE).click()
    expect(page.locator("article")).to_have_count(len(stored))
    assert headlines(page) == [a["title"] for a in stored]
    expect(page.get_by_role("button", name=MORE)).to_have_count(0)


def test_a_reader_can_scan_expand_and_open_a_story(system, open_page):
    page = open_page("/")
    rain = page.locator("article", has_text="തിരുവനന്തപുരത്ത് ശക്തമായ മഴ; സ്കൂളുകൾക്ക് അവധി")
    expect(rain).to_contain_text("Publisher malayalam")
    expect(rain.locator("time")).to_have_attribute("datetime", "2026-12-18T05:27:53Z")
    expect(page.locator("article", has_text="തീയതിയില്ലാത്ത വാർത്ത")).to_contain_text("തീയതി ലഭ്യമല്ല")

    description = "ജില്ലയിൽ മഞ്ഞ അലർട്ട് & ജാഗ്രത."
    expect(page.get_by_text(description)).to_have_count(0)
    rain.get_by_role("button", name=SHOW).click()
    expect(rain.get_by_text(description)).to_be_visible()
    rain.get_by_role("button", name=HIDE).click()
    expect(page.get_by_text(description)).to_have_count(0)

    with page.expect_popup() as opened:
        rain.get_by_role("link").click()
    opened.value.wait_for_url("https://publisher-one.example/news/rain-1?id=101&utm_source=rss&utm_medium=feed")
    assert opened.value.evaluate("window.opener") is None
    assert page.url == f"{system.site}/"


def test_malayalam_uses_its_own_font_and_fits_a_phone(open_page):
    page = open_page("/", viewport={"width": 360, "height": 740}, is_mobile=True, has_touch=True)
    page.get_by_role("button", name=MORE).click()
    expect(page.get_by_text(LONG_WORD)).to_be_visible()  # one word, far wider than the screen
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    loaded = page.evaluate("document.fonts.ready.then(all => [...all]"
                           ".filter(font => font.status === 'loaded').map(font => font.family))")
    assert any("Malayalam" in family for family in loaded), loaded


def test_scripts_in_a_feed_never_run(open_page):
    """Feed text reaches the page as text (SP-047)."""
    hostile = {a["title"]: a["description"] for a in articles() if a["source"]["name"] == "Publisher hostile"}
    assert hostile["Hostile markup"] == "Words before and after"
    # Escaped markup is stored as the words it is, so only the page's own escaping protects the reader.
    escaped = hostile["Hostile escaped markup"]
    assert "<img" in escaped and "<script>" in escaped

    page = open_page("/")
    for title in ("Hostile markup", "Hostile escaped markup"):
        page.locator("article", has_text=title).get_by_role("button", name=SHOW).click()
    expect(page.get_by_text(escaped)).to_be_visible()
    page.get_by_text("Words before and after").click()
    page.wait_for_load_state("networkidle")
    assert page.evaluate("window.pwned") is None
    assert page.locator("article").locator("script, img, iframe, svg, [onclick], [onerror]").count() == 0
    assert page.locator('a[href^="javascript:"]').count() == 0

    # The same text does run where a page inserts it as HTML. Without this, the checks above
    # could pass only because the payload is broken.
    unsafe = page.context.new_page()
    unsafe.evaluate("html => { document.body.innerHTML = html }", escaped)
    unsafe.wait_for_function("window.pwned === 1")


def test_an_admin_sees_the_failed_feed_and_refreshes(system, feeds, open_page):
    page = open_page("/admin")
    page.wait_for_url("**/admin/login")
    page.get_by_label("Email").fill(os.environ["ADMIN_BOOTSTRAP_EMAIL"])
    page.get_by_label("Password").fill(os.environ["ADMIN_BOOTSTRAP_PASSWORD"])
    page.get_by_role("button", name="Sign in").click()

    sources = page.get_by_role("region", name="Sources")
    expect(sources.get_by_role("row", name="Publisher missing")).to_contain_text("HTTP 404")
    expect(sources.get_by_role("row", name="Publisher malayalam")).to_contain_text("None")
    expect(page.get_by_role("region", name="Recent errors")).to_contain_text("HTTP 404")
    runs = page.get_by_role("region", name="Recent runs").locator("tbody tr")
    expect(runs).to_have_count(1)

    before = len(articles())
    feeds.pages["/older"] = new_story()
    page.get_by_role("button", name="Refresh now").click()
    expect(runs).to_have_count(2)
    expect(page.get_by_role("button", name="Refresh now")).to_be_visible()

    # Only the new story was added: everything the first run stored was recognised.
    assert len(articles()) == before + 1
    reader = open_page("/")
    assert headlines(reader)[0] == "ഇപ്പോൾ കിട്ടിയ വാർത്ത"
