"""The picture link that a feed gives with an article. Pictures themselves are never fetched."""
from datetime import UTC, datetime

import pytest
from ingestion_support import db, migrated_url, serve, source  # noqa: F401
from sqlalchemy import select

from app.models import Article
from spandanam_ingestion.normalizer import normalize_entry
from spandanam_ingestion.parser import parse_feed
from spandanam_ingestion.runner import run_ingestion

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
BIG, SMALL = "https://p.example/w-1280,h-720,big.webp", "https://p.example/small.webp"
CONTENT = f'<media:content url="{BIG}" medium="image"/>'


def feed(*items):
    inner = "".join(f"<item><title>t{n}</title><link>https://one.example/{n}</link>{item}</item>"
                    for n, item in enumerate(items))
    return ('<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel><title>t</title>'
            f"{inner}</channel></rss>").encode()


def image(item):
    [entry] = parse_feed(feed(item)).entries
    return normalize_entry(entry, source_language="ml", now=NOW).image_url


@pytest.mark.parametrize("item, expected", [
    ("", None),
    (CONTENT, BIG),
    (f'<media:content url="{BIG}" type="image/jpeg" height="390" width="690"/>', BIG),
    (f'<enclosure url="{BIG}" length="0" type="image/*"/>', BIG),
    (f'{CONTENT}<media:thumbnail url="{SMALL}"/><media:thumbnail url="https://p.example/tiny.webp"/>', SMALL),
    (f'<media:content url="https://p.example/v.mp4" medium="video"/>{CONTENT}', BIG),
    ('<media:content url="https://p.example/v.mp4" medium="video"/>', None),
    ('<enclosure url="https://p.example/a.mp3" length="1" type="audio/mpeg"/>', None),
    ("<description>&lt;img src='https://p.example/tracker.gif'&gt;x</description>", None),
    ('<media:thumbnail url="javascript:alert(1)"/>', None),
    ('<media:thumbnail url="data:image/png;base64,AAAA"/>', None),
    ('<media:thumbnail url="/relative.webp"/>', None),
])
def test_which_picture_is_used(item, expected):
    assert image(item) == expected


def images(db):  # noqa: F811
    with db() as session:
        return dict(session.execute(select(Article.title, Article.image_url)).all())


def test_saved_articles_get_a_missing_picture_but_never_a_different_one(db):  # noqa: F811
    one = source("one")
    first = run_ingestion([one], fetch=serve({one.feed_url: feed("", CONTENT, "")}))
    assert first.articles_inserted == 3
    assert images(db) == {"t0": None, "t1": BIG, "t2": None}
    later = f'<media:thumbnail url="{SMALL}"/>'
    again = run_ingestion([one], fetch=serve({one.feed_url: feed(later, later, "")}))
    assert (again.articles_inserted, again.duplicates_skipped) == (0, 3)
    assert images(db) == {"t0": SMALL, "t1": BIG, "t2": None}


def test_a_picture_is_only_added_to_the_same_publishers_article(db):  # noqa: F811
    one, two = source("one"), source("two")
    run_ingestion([one, two], fetch=serve({one.feed_url: feed(""), two.feed_url: feed("")}))
    run_ingestion([one], fetch=serve({one.feed_url: feed(CONTENT)}))
    with db() as session:
        assert sorted(session.scalars(select(Article.image_url)), key=str) == [None, BIG]
