"""Cleans raw entries without changing what the publisher wrote (SP-014)."""
import html
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx

from spandanam_ingestion.parser import RawEntry

MAX_DESCRIPTION_CHARS = 1000  # some feeds put the whole article here; the PRD forbids copying it
MAX_URL_BYTES = 2000          # longer values don't fit PostgreSQL's unique index
MAX_FUTURE = timedelta(hours=1)
EARLIEST_DATE = datetime(1995, 1, 1, tzinfo=UTC)

# Only parameters that are known to track clicks. Anything else may identify the article.
TRACKING_PARAMS = frozenset({
    "fbclid", "gclid", "dclid", "gbraid", "wbraid", "msclkid", "yclid", "igshid", "mc_cid", "mc_eid",
})
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")  # PostgreSQL text can't hold these
_LANGUAGE = re.compile(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,6})?")
_JOINERS = "\u200c\u200d"
_VIRAMAS = "\u0d4d\u094d"  # Malayalam, Devanagari


@dataclass(frozen=True)
class NormalizedArticle:
    title: str
    description: str | None
    original_url: str
    normalized_url: str
    language: str | None
    published_at: datetime | None
    image_url: str | None = None


def normalize_entry(entry: RawEntry, *, source_language: str | None, now: datetime) -> NormalizedArticle | None:
    """A storable article, or None when the entry has no usable headline or link."""
    title = _clean_text(_html_to_text(entry.title) if entry.title_is_html else entry.title)
    original_url = _UNSTORABLE.sub("", entry.link).strip()
    normalized_url = normalize_url(original_url)
    if not title or normalized_url is None:
        return None
    description = _clean_text(_html_to_text(entry.description)) if entry.description else ""
    return NormalizedArticle(
        title=title,
        description=_shorten(description, MAX_DESCRIPTION_CHARS) or None,
        original_url=original_url,
        normalized_url=normalized_url,
        # The configured language wins: many Malayalam feeds still declare WordPress's default en-US.
        language=source_language or _language(entry.language),
        published_at=_reliable_date(entry.published_at, now),
        image_url=_image_url(entry.image_url),
    )


def normalize_url(value: str) -> str | None:
    """Conservative canonical form used only for duplicate checks; None if it isn't a usable link.

    Lowercases the scheme and host, and drops default ports, fragments and known tracking
    parameters. Paths and all other parameters stay byte for byte as published.
    """
    match = re.fullmatch(r"(https?)://([^/?#\s]+)([^?#\s]*)(?:\?([^#\s]*))?(?:#\S*)?", value, re.I)
    if match is None or len(value.encode()) > MAX_URL_BYTES:
        return None
    try:
        if not httpx.URL(value).host or urlsplit(value).port == 0:  # .port raises when out of range
            return None
    except (httpx.InvalidURL, ValueError):
        return None
    scheme, host, path, query = match[1].lower(), match[2].lower(), match[3] or "/", match[4]
    host = host.removesuffix(":443" if scheme == "https" else ":80")
    kept = [pair for pair in (query or "").split("&") if pair and not _is_tracking(pair)]
    return f"{scheme}://{host}{path}" + ("?" + "&".join(kept) if kept else "")


def _image_url(value: str | None) -> str | None:
    """The link as published, or None when a browser couldn't load it as an http(s) picture."""
    value = _UNSTORABLE.sub("", value or "").strip()
    return value if normalize_url(value) else None


def _is_tracking(pair: str) -> bool:
    name = pair.split("=", 1)[0].lower()
    return name.startswith("utm_") or name in TRACKING_PARAMS


def _reliable_date(value: datetime | None, now: datetime) -> datetime | None:
    """NULL for impossible dates. A future one would pin its article to the top of the feed."""
    if value is None or not EARLIEST_DATE <= value <= now + MAX_FUTURE:
        return None
    return value.astimezone(UTC)


def _language(value: str | None) -> str | None:
    value = (value or "").strip()
    return value if _LANGUAGE.fullmatch(value) else None


def _clean_text(value: str) -> str:
    # \s doesn't match the zero-width joiners that Malayalam spelling needs, so they survive.
    return re.sub(r"\s+", " ", _UNSTORABLE.sub("", value)).strip()


def _shorten(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text.rfind(" ", 0, limit)
    if cut < limit // 2:  # no usable space: step back to where a new letter starts
        cut = limit - 1
        while cut > 0 and (unicodedata.category(text[cut]).startswith("M") or text[cut] in _JOINERS
                           or text[cut - 1] in _JOINERS + _VIRAMAS):
            cut -= 1
    return text[:cut].rstrip() + "…"


class _TextExtractor(HTMLParser):
    SKIPPED = {"script", "style"}
    INLINE = {"a", "abbr", "b", "bdi", "cite", "code", "em", "font", "i", "mark", "s", "small",
              "span", "strong", "sub", "sup", "u"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skipping = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in self.SKIPPED:
            self.skipping += 1
        elif tag not in self.INLINE:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIPPED:
            self.skipping = max(0, self.skipping - 1)
        elif tag not in self.INLINE:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.skipping:
            self.parts.append(data)


def _html_to_text(value: str) -> str:
    """Plain text only: tags, scripts and attributes never reach the database."""
    if "<" not in value:
        return html.unescape(value)
    extractor = _TextExtractor()
    extractor.feed(value)
    extractor.close()
    return "".join(extractor.parts)
