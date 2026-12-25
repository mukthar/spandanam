from datetime import UTC, datetime, timedelta, timezone

import pytest

from spandanam_ingestion.normalizer import MAX_DESCRIPTION_CHARS, normalize_entry, normalize_url
from spandanam_ingestion.parser import RawEntry

NOW = datetime(2026, 12, 18, 12, tzinfo=UTC)


def normalize(source_language="ml", **changes):
    entry = RawEntry(**{"title": "T", "title_is_html": False, "link": "https://a.example/1",
                        "description": None, "published_at": None, "language": None, **changes})
    return normalize_entry(entry, source_language=source_language, now=NOW)


def test_malayalam_survives_byte_for_byte():
    # Atomic chillu, old chillu with ZWJ, ZWNJ and a conjunct. None may be altered or re-composed.
    title = "അവൻ അവന്\u200d തമിഴ്\u200cനാട് ക്ഷേത്രം"
    article = normalize(title=f"\n  {title}\t ", description=f"<p>{title}</p>")
    assert article.title == title
    assert article.description == title


@pytest.mark.parametrize("title, is_html, expected", [
    ("a  b\n c", False, "a b c"),
    ("A &amp; B &#8216;x&#8217;", True, "A & B ‘x’"),
    ("<b>Bold</b> move", True, "Bold move"),
    ("1 < 2 and AT&amp;T", False, "1 < 2 and AT&amp;T"),  # plain text is left as published
    ("nul\x00 and \ud800 surrogate", False, "nul and surrogate"),
])
def test_titles(title, is_html, expected):
    assert normalize(title=title, title_is_html=is_html).title == expected


def test_description_is_plain_text():
    article = normalize(description='<p onclick="x()">One<br>two</p><script>alert(1)</script>'
                                    '<style>p{}</style><img src=x onerror=alert(1)><p>t<b>hr</b>ee &amp; 4</p>')
    assert article.description == "One two three & 4"
    assert normalize(description="<p> </p>").description is None
    assert normalize(description=None).description is None


def test_long_descriptions_end_on_a_whole_word_or_letter():
    words = normalize(description="വാർത്ത " * 500).description
    assert len(words) <= MAX_DESCRIPTION_CHARS + 1 and words.endswith("വാർത്ത…")
    for pad in range(4):
        joined = normalize(description="a" * pad + "ക്ഷേ" * 1000).description
        assert len(joined) <= MAX_DESCRIPTION_CHARS + 1 and joined.endswith("ക്ഷേ…")


@pytest.mark.parametrize("url, expected", [
    ("HTTPS://News.Example:443/A/B/?id=7&utm_source=rss&UTM_Medium=x&fbclid=1#top", "https://news.example/A/B/?id=7"),
    ("http://a.example", "http://a.example/"),
    ("http://a.example:8080/x", "http://a.example:8080/x"),
    ("https://a.example/?p=12&ref=home&b=2&a=1", "https://a.example/?p=12&ref=home&b=2&a=1"),
    ("https://a.example/x?q=%E0%B4%95+b%2Fc&empty=", "https://a.example/x?q=%E0%B4%95+b%2Fc&empty="),
    ("https://a.example/വാർത്ത-1", "https://a.example/വാർത്ത-1"),
    ("https://a.example/x?utm_source=rss", "https://a.example/x"),
])
def test_url_normalization_is_conservative(url, expected):
    assert normalize_url(url) == expected
    assert normalize_url(expected) == expected
    assert normalize(link=f" {url} ").original_url == url


@pytest.mark.parametrize("url", [
    "", "javascript:alert(1)", "data:text/html,x", "/relative", "ftp://a.example/x", "https://", "https:///x",
    "https://a.example/a b", "https://a.example:99999999/x", "https://a.example/" + "ക" * 700,
])
def test_entries_without_a_usable_link_are_dropped(url):
    assert normalize(link=url) is None


def test_entries_without_a_headline_are_dropped():
    assert normalize(title=" ") is None
    assert normalize(title="<b></b>", title_is_html=True) is None


def test_dates_are_stored_in_utc():
    ist = timezone(timedelta(hours=5, minutes=30))
    result = normalize(published_at=datetime(2026, 12, 18, 10, tzinfo=ist)).published_at
    assert result == datetime(2026, 12, 18, 4, 30, tzinfo=UTC) and result.tzinfo is UTC


@pytest.mark.parametrize("published, kept", [
    (None, False), (NOW + timedelta(minutes=30), True), (NOW + timedelta(hours=5), False),
    (datetime(1970, 1, 1, tzinfo=UTC), False),
])
def test_impossible_dates_become_null(published, kept):
    assert normalize(published_at=published).published_at == (published if kept else None)


@pytest.mark.parametrize("configured, declared, expected", [
    ("ml", "en-US", "ml"), (None, "en-US", "en-US"), (None, None, None), (None, "x" * 50, None),
])
def test_configured_language_wins(configured, declared, expected):
    assert normalize(source_language=configured, language=declared).language == expected
