import asyncio
import gzip
import socket
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest

from app.core.config import get_ingestion_settings
from ingestion_support import fixture_bytes, ingestion_env  # noqa: F401
from spandanam_ingestion import fetcher
from spandanam_ingestion.errors import FetchError
from spandanam_ingestion.fetcher import Validators, fetch_feed

PUBLIC_IP = "93.184.215.14"
RSS = {"content-type": "application/rss+xml"}


@pytest.fixture(autouse=True)
def dns(monkeypatch):
    """No test touches real DNS. Unknown names resolve to one public address."""
    names = {}

    async def getaddrinfo(self, host, port, **_):
        addresses = names.get(host, [PUBLIC_IP])
        if not addresses:
            raise socket.gaierror("unknown host")
        return [(socket.AF_INET6 if ":" in a else socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, port))
                for a in addresses]

    monkeypatch.setattr(asyncio.BaseEventLoop, "getaddrinfo", getaddrinfo)
    return names


def fetch(handler, url="https://news.example/feed", validators=None):
    return fetch_feed(url, validators, transport=httpx.MockTransport(handler))


def test_fetches_a_feed_from_the_checked_address():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, headers={**RSS, "etag": '"v1"'}, content=fixture_bytes("malayalam_rss.xml"))

    result = fetch(handler)
    assert result.content == fixture_bytes("malayalam_rss.xml")
    assert result.validators == Validators('"v1"', None)
    [request] = seen
    assert request.url.host == PUBLIC_IP
    assert request.headers["host"] == "news.example"
    assert request.extensions["sni_hostname"] == "news.example"
    assert request.headers["user-agent"].startswith("SPANDANAM/")


def test_user_agent_includes_the_contact(ingestion_env):  # noqa: F811
    ingestion_env(INGESTION_CONTACT="ops@example.test")
    assert "ops@example.test" in fetcher.user_agent()


def test_unchanged_feed_is_not_downloaded_again():
    def handler(request):
        assert request.headers["if-none-match"] == '"v1"'
        assert request.headers["if-modified-since"] == "yesterday"
        return httpx.Response(304)

    sent = Validators('"v1"', "yesterday")
    result = fetch(handler, validators=sent)
    assert result.not_modified and result.validators == sent


@pytest.mark.parametrize("status", [304, 403, 404, 429, 500, 503])
def test_http_errors(status):
    with pytest.raises(FetchError, match=f"HTTP {status}"):
        fetch(lambda _: httpx.Response(status))


@pytest.mark.parametrize("error, message", [
    (httpx.ReadTimeout("x"), "Timed out"),
    (httpx.ConnectTimeout("x"), "Timed out"),
    (httpx.ConnectError("secret detail"), r"Connection failed \(ConnectError\)"),
])
def test_network_errors(error, message):
    def handler(_):
        raise error
    with pytest.raises(FetchError, match=message) as err:
        fetch(handler)
    assert "secret" not in str(err.value)


def test_slow_drip_hits_the_total_timeout(monkeypatch):
    monkeypatch.setattr(fetcher, "TOTAL_TIMEOUT_SECONDS", 0.1)

    async def drip():
        while True:
            yield b"x"
            await asyncio.sleep(0.01)

    with pytest.raises(FetchError, match="Timed out"):
        fetch(lambda _: httpx.Response(200, headers=RSS, content=drip()))


def test_oversized_responses_are_cut_off(monkeypatch):
    monkeypatch.setattr(fetcher, "MAX_RESPONSE_BYTES", 1000)
    big = b"x" * 1001
    zipped = gzip.compress(big)
    assert len(zipped) < 1000

    async def stream():  # no content-length
        yield big

    for response in (
        httpx.Response(200, headers=RSS, content=big),
        httpx.Response(200, headers=RSS, content=stream()),
        httpx.Response(200, headers={**RSS, "content-encoding": "gzip"}, content=zipped),
    ):
        with pytest.raises(FetchError, match="larger than"):
            fetch(lambda _, r=response: r)


@pytest.mark.parametrize("content_type", ["image/png", "application/pdf", "application/json"])
def test_unexpected_content_type(content_type):
    with pytest.raises(FetchError, match="Unexpected content type"):
        fetch(lambda _: httpx.Response(200, headers={"content-type": content_type}, content=b"x"))


@pytest.mark.parametrize("addresses", [
    ["127.0.0.1"], ["10.1.2.3"], ["172.16.0.1"], ["192.168.1.1"], ["169.254.169.254"], ["100.64.0.1"],
    ["0.0.0.0"], ["224.0.0.1"], ["::1"], ["fe80::1"], ["fd00::1"], ["::ffff:127.0.0.1"],
    ["64:ff9b::7f00:1"], ["::7f00:1"], ["2002:7f00:1::"],
    [PUBLIC_IP, "10.0.0.1"],  # one bad address is enough
])
def test_hosts_that_resolve_inwards_are_blocked(dns, addresses):
    dns["news.example"] = addresses

    def handler(_):
        raise AssertionError("connected to a blocked address")
    with pytest.raises(FetchError, match="private or internal"):
        fetch(handler)


def test_unknown_host(dns):
    dns["news.example"] = []
    with pytest.raises(FetchError, match="resolve"):
        fetch(lambda _: httpx.Response(200))


def test_falls_back_to_the_next_address(dns):
    dns["news.example"] = ["2606:2800:21f::1", PUBLIC_IP, "93.184.215.15"]
    tried = []

    def handler(request):
        tried.append(request.url.host)
        if len(tried) == 1:
            raise httpx.ConnectError("down")
        return httpx.Response(200, headers=RSS, content=b"ok")

    assert fetch(handler).content == b"ok"
    assert tried == [PUBLIC_IP, "93.184.215.15"]  # IPv4 first


def test_redirects_are_followed_and_rechecked():
    def handler(request):
        if request.headers["host"] == "news.example":
            return httpx.Response(301, headers={"location": "https://www.news.example/feed.xml"})
        return httpx.Response(200, headers=RSS, content=b"ok")

    assert fetch(handler).url == "https://www.news.example/feed.xml"


@pytest.mark.parametrize("location", [
    "http://127.0.0.1/", "http://169.254.169.254/latest/meta-data", "http://localhost/", "file:///etc/passwd",
    "http://inside.example/", "//[::1]/", "http://user:pw@news.example/",
])
def test_redirects_inwards_are_blocked(dns, location):
    dns["inside.example"] = ["10.0.0.5"]
    hops = []

    def handler(request):
        hops.append(request)
        return httpx.Response(302, headers={"location": location})

    with pytest.raises(FetchError, match="Blocked URL"):
        fetch(handler)
    assert len(hops) == 1


@pytest.mark.parametrize("host", [
    "127.0.0.1", "localhost", "127.1", "0x7f.0.0.1", "0177.0.0.1", "2130706433", "0.0.0.0", "[::1]", "[::ffff:127.0.0.1]",
])
def test_a_server_on_this_machine_is_never_contacted(monkeypatch, host):
    """No mocks: a real server, the real resolver and the settings that production uses."""
    monkeypatch.undo()
    monkeypatch.setenv("APP_ENV", "production")
    get_ingestion_settings.cache_clear()
    contacted = threading.Event()
    with socket.create_server(("127.0.0.1", 0)) as server:
        def accept():
            try:
                server.accept()[0].close()
                contacted.set()
            except OSError:  # nobody came before the server closed
                pass

        listener = threading.Thread(target=accept, daemon=True)
        listener.start()
        try:
            with pytest.raises(FetchError, match="Blocked URL"):
                fetch_feed(f"http://{host}:{server.getsockname()[1]}/feed")
        finally:
            get_ingestion_settings.cache_clear()
    assert not contacted.is_set()


def test_redirect_loops_end():
    with pytest.raises(FetchError, match="redirects"):
        fetch(lambda _: httpx.Response(302, headers={"location": "/feed"}))
    with pytest.raises(FetchError, match="without a destination"):
        fetch(lambda _: httpx.Response(302))


def test_slow_certificate_loading_is_not_counted_against_the_publisher(monkeypatch, ingestion_env):  # noqa: F811
    """Seen on Windows: httpx loaded its own certificate file for every feed, about 55 seconds each."""
    class Feed(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/rss+xml")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *args):
            pass

    loads, load = [], ssl.create_default_context

    def slow_load(**kwargs):
        loads.append(kwargs)
        time.sleep(1.2)
        return load(**kwargs)

    monkeypatch.setattr(ssl, "create_default_context", slow_load)
    monkeypatch.setattr(fetcher, "TOTAL_TIMEOUT_SECONDS", 1)
    ingestion_env(INGESTION_ALLOW_LOOPBACK="true")
    fetcher._tls_context.cache_clear()
    with HTTPServer(("127.0.0.1", 0), Feed) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for _ in range(2):
                assert fetch_feed(f"http://127.0.0.1:{server.server_port}/feed").content == b"ok"
        finally:
            server.shutdown()
            fetcher._tls_context.cache_clear()
    assert loads == [{}]  # once, and from the operating system rather than a file


def test_certificate_errors_are_named():
    def handler(_):
        raise httpx.ConnectError("x") from ssl.SSLCertVerificationError("self-signed")
    with pytest.raises(FetchError, match="certificate could not be verified"):
        fetch(handler)
