"""Downloads one feed safely (SP-012).

Every hop is checked: scheme, host and all resolved addresses. The connection then goes to the
address that was checked, so a DNS answer that changes in between can't redirect it inwards.
"""
import asyncio
import re
import socket
import ssl
from dataclasses import dataclass
from functools import lru_cache
from importlib.metadata import version

import httpx

from app.core.config import get_ingestion_settings
from spandanam_ingestion.errors import FetchError
from spandanam_ingestion.net_guard import check_url, is_allowed_address, parse_ip

TIMEOUT = httpx.Timeout(10, connect=5)
TOTAL_TIMEOUT_SECONDS = 30.0  # the whole fetch, including DNS and redirects
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 5
REDIRECT_CODES = {301, 302, 303, 307, 308}
# text/html and text/plain stay because publishers often mislabel feeds; the parser decides.
FEED_CONTENT_TYPE = re.compile(r"xml|rss|atom|^text/(html|plain)$", re.I)


@dataclass(frozen=True)
class Validators:
    """What a server gave us to ask "has this changed?" next time."""

    etag: str | None = None
    last_modified: str | None = None


@dataclass(frozen=True)
class FetchResult:
    content: bytes  # empty when not_modified
    content_type: str | None
    url: str
    validators: Validators
    not_modified: bool = False


def user_agent() -> str:
    contact = get_ingestion_settings().contact.strip()
    return f"SPANDANAM/{version('spandanam-ingestion')} (RSS reader{'; ' + contact if contact else ''})"


@lru_cache
def _tls_context() -> ssl.SSLContext:
    """The operating system's trusted certificates, loaded once per process.

    Left alone, httpx loads its own certificate file for every client. On one Windows PC that took
    about 55 seconds, used up the whole deadline and made every feed look like it had timed out.
    """
    return ssl.create_default_context()


def fetch_feed(url: str, validators: Validators | None = None, *,
               transport: httpx.AsyncBaseTransport | None = None) -> FetchResult:
    """Fetch a feed or raise FetchError. `transport` lets tests mock HTTP."""
    context = _tls_context()  # before the deadline starts: loading it is not the publisher's delay
    return asyncio.run(_fetch_with_deadline(url, validators or Validators(), transport, context))


async def _fetch_with_deadline(url: str, validators: Validators,
                               transport: httpx.AsyncBaseTransport | None,
                               context: ssl.SSLContext) -> FetchResult:
    try:
        async with asyncio.timeout(TOTAL_TIMEOUT_SECONDS):
            # trust_env=False: a proxy would resolve names itself, bypassing the address check.
            async with httpx.AsyncClient(timeout=TIMEOUT, transport=transport, verify=context,
                                         trust_env=False, follow_redirects=False) as client:
                return await _fetch(client, url, validators)
    except (TimeoutError, httpx.TimeoutException):
        raise FetchError("Timed out") from None
    except httpx.HTTPError as exc:
        if _is_certificate_error(exc):
            raise FetchError("The server's certificate could not be verified") from None
        raise FetchError(f"Connection failed ({type(exc).__name__})") from None


def _is_certificate_error(exc: BaseException | None) -> bool:
    while exc is not None:
        if isinstance(exc, ssl.SSLCertVerificationError):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


async def _fetch(client: httpx.AsyncClient, start_url: str, validators: Validators) -> FetchResult:
    headers = {
        "User-Agent": user_agent(),
        "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, text/xml;q=0.9, */*;q=0.1",
        "Accept-Encoding": "gzip",
    }
    if validators.etag:
        headers["If-None-Match"] = validators.etag
    if validators.last_modified:
        headers["If-Modified-Since"] = validators.last_modified

    url = _checked(start_url)
    for _ in range(MAX_REDIRECTS + 1):
        response = await _send(client, url, headers)
        try:
            if response.status_code in REDIRECT_CODES:
                location = response.headers.get("location")
                if not location:
                    raise FetchError("Redirect without a destination")
                try:
                    url = _checked(url.join(location))
                except httpx.InvalidURL:
                    raise FetchError("Blocked URL: malformed URL") from None
                continue
            return await _read(response, url, validators)
        finally:
            await response.aclose()
    raise FetchError(f"More than {MAX_REDIRECTS} redirects")


def _checked(url: str | httpx.URL) -> httpx.URL:
    try:
        return check_url(url, allow_loopback=get_ingestion_settings().allow_loopback)
    except ValueError as exc:
        raise FetchError(f"Blocked URL: {exc}") from None


async def _resolve(host: str, port: int) -> list[str]:
    """The host's addresses, IPv4 first. Refuses the host if any address is not public."""
    if parse_ip(host) is not None:
        addresses = [host]
    else:
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except (OSError, UnicodeError):
            raise FetchError("Could not resolve the host name") from None
        infos.sort(key=lambda info: info[0] != socket.AF_INET)
        addresses = list(dict.fromkeys(info[4][0] for info in infos))
    allow_loopback = get_ingestion_settings().allow_loopback
    for address in addresses:
        ip = parse_ip(address)
        if ip is None or not is_allowed_address(ip, allow_loopback=allow_loopback):
            raise FetchError("Blocked URL: host resolves to a private or internal address")
    if not addresses:
        raise FetchError("Could not resolve the host name")
    return addresses


async def _send(client: httpx.AsyncClient, url: httpx.URL, headers: dict[str, str]) -> httpx.Response:
    port = url.port or (443 if url.scheme == "https" else 80)
    addresses = await _resolve(url.raw_host.decode("ascii"), port)
    # Connect to the checked address, but keep the real name for Host, SNI and the certificate.
    extensions = {} if parse_ip(url.host) else {"sni_hostname": url.raw_host.decode("ascii")}
    for position, address in enumerate(addresses, start=1):
        request = client.build_request(
            "GET", url.copy_with(host=address), extensions=extensions,
            headers={**headers, "Host": url.netloc.decode("ascii")})
        try:
            return await client.send(request, stream=True)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            if position == len(addresses):
                raise
    raise AssertionError("unreachable: _resolve never returns an empty list")


async def _read(response: httpx.Response, url: httpx.URL, sent: Validators) -> FetchResult:
    if response.status_code == 304 and (sent.etag or sent.last_modified):
        return FetchResult(b"", None, str(url), sent, not_modified=True)
    if response.status_code != 200:
        raise FetchError(f"HTTP {response.status_code}")

    content_type = response.headers.get("content-type")
    media_type = (content_type or "").split(";")[0].strip()
    if media_type and not FEED_CONTENT_TYPE.search(media_type):
        raise FetchError(f"Unexpected content type: {media_type[:80]}")

    too_large = FetchError(f"Response is larger than {MAX_RESPONSE_BYTES // (1024 * 1024)} MB")
    declared = response.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES:
        raise too_large
    body = bytearray()
    async for chunk in response.aiter_bytes():  # counts decompressed bytes
        body += chunk
        if len(body) > MAX_RESPONSE_BYTES:
            raise too_large
    return FetchResult(
        bytes(body), content_type, str(url),
        Validators(response.headers.get("etag"), response.headers.get("last-modified")))
