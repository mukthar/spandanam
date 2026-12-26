"""Turns feed bytes into raw entries (SP-013). Cleaning up values is the normalizer's job."""
import calendar
import io
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import feedparser

from spandanam_ingestion.errors import ParseError

_INDIAN_TIME = re.compile(r"\bIST\s*$")
_CLOSING_TAG = re.compile(rb"</\s*(?:[\w.-]+:)?(?:rss|feed|RDF)\s*>", re.I)


def _parse_indian_time(value: str) -> tuple | None:
    """feedparser ignores "IST" and reads the time as UTC, 5.5 hours in the future."""
    if not _INDIAN_TIME.search(value):
        return None
    return parsedate_to_datetime(_INDIAN_TIME.sub("+0530", value)).utctimetuple()


feedparser.registerDateHandler(_parse_indian_time)


@dataclass(frozen=True)
class RawEntry:
    title: str
    title_is_html: bool
    link: str
    description: str | None
    published_at: datetime | None
    language: str | None
    image_url: str | None = None


@dataclass(frozen=True)
class ParsedFeed:
    entries: list[RawEntry]
    recovered: bool  # not well-formed XML, but the entries could still be read


def parse_feed(content: bytes, *, content_type: str | None = None, url: str | None = None) -> ParsedFeed:
    """Parse RSS or Atom. An empty but valid feed is fine; anything unreadable raises ParseError."""
    if not content.strip():
        raise ParseError("Feed is empty")
    headers = {"content-type": content_type or "application/xml"}
    if url:
        headers["content-location"] = url  # base for relative links
    try:
        # BytesIO, not bytes: feedparser would try to open a bare string as a file or URL.
        feed = feedparser.parse(io.BytesIO(content), response_headers=headers)
    except Exception as exc:  # untrusted input: feedparser can raise almost anything
        raise ParseError(f"Feed could not be parsed ({type(exc).__name__})") from exc
    if not feed.get("version"):
        raise ParseError("Not an RSS or Atom feed")
    # feedparser recovers entries from a feed that was cut off, but the last one may hold half a
    # headline or half a URL. The next poll gets the whole feed, so don't store any of it.
    if not _CLOSING_TAG.search(content[-4096:]):
        raise ParseError("Feed is incomplete")
    recovered = bool(feed.get("bozo")) and not isinstance(
        feed.get("bozo_exception"), (feedparser.CharacterEncodingOverride, feedparser.NonXMLContentType))
    if recovered and not feed.entries:
        raise ParseError("Feed is malformed")
    language = feed.feed.get("language")
    return ParsedFeed([_raw_entry(entry, language) for entry in feed.entries], recovered)


def _raw_entry(entry: feedparser.FeedParserDict, feed_language: str | None) -> RawEntry:
    title = entry.get("title_detail") or {}
    return RawEntry(
        title=entry.get("title") or "",
        title_is_html=title.get("type") in ("text/html", "application/xhtml+xml"),
        link=entry.get("link") or "",
        description=_description(entry),
        published_at=_date(entry),
        language=title.get("language") or feed_language,
        image_url=_image_url(entry),
    )


def _description(entry: feedparser.FeedParserDict) -> str | None:
    """The entry's summary. feedparser fills a missing one with the full article body
    (content:encoded), which MVP 1.0 must not store."""
    summary = entry.get("summary")
    if not summary or any(summary == body.get("value") for body in entry.get("content") or []):
        return None
    return summary


def _image_url(entry: feedparser.FeedParserDict) -> str | None:
    """The picture the feed names for this entry. Thumbnails come first, because cards are small.

    Pictures inside the description or article HTML are ignored: they can be adverts or trackers.
    """
    pictures = [item.get("url") for item in entry.get("media_thumbnail") or []]
    pictures += [item.get("url") for item in entry.get("media_content") or [] if _is_image(item)]
    pictures += [item.get("href") for item in entry.get("enclosures") or [] if _is_image(item)]
    return next((url for url in pictures if url), None)


def _is_image(item: dict) -> bool:
    return item.get("medium") == "image" or (item.get("type") or "").lower().startswith("image/")


def _date(entry: feedparser.FeedParserDict) -> datetime | None:
    """Published date; the updated date only when the feed gives no published date at all."""
    parsed = entry.get("published_parsed") if entry.get("published") else entry.get("updated_parsed")
    if not parsed:
        return None
    try:
        return datetime.fromtimestamp(calendar.timegm(parsed), UTC)
    except (ValueError, OverflowError, OSError):
        return None
