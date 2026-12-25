"""SSRF rules shared by sources.yaml validation and the fetcher (TDD sections 5 and 10)."""
import ipaddress

import httpx

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_IPV4_COMPATIBLE = ipaddress.ip_network("::/96")
_INTERNAL_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa")


def is_public_address(ip: IPAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address):
        embedded = ip.ipv4_mapped or ip.sixtofour
        if embedded is None and (ip in _NAT64 or ip in _IPV4_COMPATIBLE):
            embedded = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if embedded is not None and not is_public_address(embedded):
            return False
    return ip.is_global and not ip.is_multicast


def is_allowed_address(ip: IPAddress, *, allow_loopback: bool = False) -> bool:
    return is_public_address(ip) or (allow_loopback and ip.is_loopback)


def parse_ip(host: str) -> IPAddress | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def check_url(value: str | httpx.URL, *, allow_loopback: bool = False) -> httpx.URL:
    """Return the parsed URL, or raise ValueError saying what is wrong with it.

    Names are only resolved when fetching, so this catches what the URL alone shows.
    """
    try:
        url = httpx.URL(value)
    except (httpx.InvalidURL, TypeError):
        raise ValueError("malformed URL") from None
    if url.scheme not in ("http", "https"):
        raise ValueError("URL must start with http:// or https://")
    if url.userinfo:
        raise ValueError("URL must not contain credentials")
    if url.port is not None and not 0 < url.port < 65536:
        raise ValueError("malformed URL")
    host = url.host.lower().rstrip(".")
    if not host:
        raise ValueError("URL has no host")
    ip = parse_ip(host)
    if ip is not None:
        if not is_allowed_address(ip, allow_loopback=allow_loopback):
            raise ValueError("private or internal network address")
    elif not (allow_loopback and host == "localhost"):
        if "." not in host or host.endswith(_INTERNAL_SUFFIXES):
            raise ValueError("private or internal host name")
    return url
