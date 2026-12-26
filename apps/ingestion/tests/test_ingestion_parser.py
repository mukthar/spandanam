from datetime import UTC, datetime

import pytest

from ingestion_support import fixture_bytes
from spandanam_ingestion.errors import ParseError
from spandanam_ingestion.parser import parse_feed


def item(inner):
    return (f'<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>'
            f"<title>t</title><item>{inner}</item></channel></rss>").encode()


def test_rss_fields():
    feed = parse_feed(fixture_bytes("malayalam_rss.xml"), content_type="text/html")
    assert not feed.recovered and len(feed.entries) == 5
    first = feed.entries[0]
    assert "തിരുവനന്തപുരത്ത്" in first.title
    assert first.link.startswith("https://publisher-one.example/news/rain-1?id=101")
    assert "മഞ്ഞ" in first.description
    assert first.language == "en-US"


def test_indian_time_is_not_read_as_utc():
    first = parse_feed(fixture_bytes("malayalam_rss.xml")).entries[0]
    assert first.published_at == datetime(2026, 12, 18, 5, 27, 53, tzinfo=UTC)


def test_atom_fields_and_date_rule():
    one, two = parse_feed(fixture_bytes("english_atom.xml")).entries
    assert (one.title, one.link) == ("Published date wins over updated", "https://publisher-two.example/a/1")
    assert one.published_at == datetime(2026, 12, 18, 2, 30, tzinfo=UTC)
    assert two.published_at == datetime(2026, 12, 18, 7, 0, tzinfo=UTC)
    assert one.language == "en"


def test_full_article_text_never_becomes_the_description():
    for name in ("malayalam_rss.xml", "english_atom.xml"):
        for entry in parse_feed(fixture_bytes(name)).entries:
            assert "FULL ARTICLE" not in (entry.description or "")
    body, summary = "<content:encoded>&lt;p&gt;BODY&lt;/p&gt;</content:encoded>", "<description>Short</description>"
    for inner in (body + summary, summary + body):
        assert parse_feed(item(inner)).entries[0].description == "Short"


@pytest.mark.parametrize("date", ["", "<pubDate>soon</pubDate>", "<pubDate>Fri, 99 Dec 2026 10:00:00 IST</pubDate>"])
def test_missing_or_unreadable_dates_are_none(date):
    assert parse_feed(item("<title>x</title>" + date)).entries[0].published_at is None


def test_valid_empty_feed_is_not_an_error():
    assert parse_feed(fixture_bytes("empty_rss.xml")).entries == []


def test_sloppy_xml_is_recovered():
    feed = parse_feed(fixture_bytes("undeclared_prefix_rss.xml"))
    assert feed.recovered and [e.title for e in feed.entries] == ["Readable story"]


@pytest.mark.parametrize("content, message", [
    (b"", "empty"), (b"  \n", "empty"),
    (fixture_bytes("not_a_feed.html"), "Not an RSS"),
    (b'{"items": []}', "Not an RSS"), (b"/etc/passwd", "Not an RSS"), (b"\x00\xff\xfe\x00", "Not an RSS"),
    (fixture_bytes("truncated_rss.xml"), "incomplete"),
    (b'<rss version="2.0"><channel><title>x</wrong></rss>', "malformed"),
])
def test_unusable_feeds_raise_a_controlled_error(content, message):
    with pytest.raises(ParseError, match=message):
        parse_feed(content)


def test_xml_entities_cannot_read_files_or_exhaust_memory(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP SECRET")
    bomb = "".join(f'<!ENTITY e{n} "{f"&e{n - 1};" * 10}">' for n in range(1, 10))
    doctype = f'<!DOCTYPE rss [<!ENTITY file SYSTEM "{secret.as_uri()}"><!ENTITY e0 "lol">{bomb}]>'
    for entity in ("file", "e9"):
        [entry] = parse_feed(doctype.encode() + item(f"<title>x &{entity}; y</title>")).entries
        assert entry.title == f"x &{entity}; y"  # left as it was written, never expanded
