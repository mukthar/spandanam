"""The story endpoints against a real migrated database."""
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from test_api_articles import NOW, add, add_source, client, engine, session  # noqa: F401

URL = "/api/v1/stories"


def add_story(session, sources, published, title="story"):
    """One article per source, a minute apart, the last one newest."""
    story_id = uuid.uuid4()
    return [add(session, source, f"{title} {n}", published - timedelta(minutes=len(sources) - 1 - n), story_id=story_id)
            for n, source in enumerate(sources)]


def leads(page):
    return [item["articles"][0]["title"] for item in page["items"]]


def test_a_story_is_listed_once_at_its_newest_article(client, session):
    one, two = add_source(session, "One"), add_source(session, "Two")
    add(session, one, "older", NOW - timedelta(hours=2))
    articles = add_story(session, [one, two, two], NOW - timedelta(hours=1))
    add(session, two, "newer", NOW)
    body = client.get(URL).json()
    assert leads(body) == ["newer", "story 2", "older"]
    assert body["next_cursor"] is None
    story = body["items"][1]
    assert story["id"] == str(articles[0].story_id)
    assert story["source_count"] == 2
    assert [a["id"] for a in story["articles"]] == [str(a.id) for a in reversed(articles)]
    assert story["articles"][0] == client.get(f"/api/v1/articles/{articles[2].id}").json()


def test_empty(client):
    assert client.get(URL).json() == {"items": [], "next_cursor": None}
    assert client.get(f"{URL}/top").json() == {"items": []}


def test_pages_cover_tied_and_undated_stories_exactly_once(client, session):
    source, other = add_source(session), add_source(session)
    ids = {str(add(session, source, f"t{n}", None if n % 2 else NOW).id) for n in range(6)}
    ids.add(str(add_story(session, [source, other], NOW)[0].story_id))
    seen, cursor = [], None
    for _ in range(4):
        page = client.get(URL, params={"limit": 2} | ({"cursor": cursor} if cursor else {})).json()
        seen += [item["id"] for item in page["items"]]
        cursor = page["next_cursor"]
    assert cursor is None
    assert len(seen) == 7 and set(seen) == ids


def test_nothing_is_skipped_when_stories_join_between_pages(client, session):
    source, other = add_source(session), add_source(session)
    articles = [add(session, source if n % 2 else other, f"t{n}", NOW - timedelta(hours=n)) for n in range(4)]
    first = client.get(URL, params={"limit": 2}).json()
    articles[0].story_id = articles[1].story_id = articles[0].id
    session.commit()
    second = client.get(URL, params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert leads(first) + leads(second) == ["t0", "t1", "t2", "t3"]


@pytest.mark.parametrize("params", [
    {"limit": 0}, {"limit": 101}, {"cursor": ""}, {"cursor": "x"}, {"cursor": f"2026-12-20_2026-12-20_{uuid.UUID(int=0)}"},
    {"cursor": f"0001-01-01T00:00+14:00_0001-01-01T00:00+14:00_{uuid.UUID(int=0)}"},
])
def test_bad_parameters_use_the_envelope(client, params):
    r = client.get(URL, params=params)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_request"


def test_top_stories_need_several_publishers_and_a_recent_article(client, session):
    now = datetime.now(UTC)
    one, two, three = (add_source(session, name) for name in ("One", "Two", "Three"))
    add(session, one, "alone", now)
    add_story(session, [one, one], now, "one publisher")
    add_story(session, [one, two], now - timedelta(hours=1), "two publishers")
    add_story(session, [one, two, three], now - timedelta(hours=9), "three publishers")
    add_story(session, [one, two, three], now - timedelta(hours=25), "yesterday")
    body = client.get(f"{URL}/top").json()
    assert leads(body) == ["three publishers 2", "two publishers 1"]
    assert [item["source_count"] for item in body["items"]] == [3, 2]
    assert len(client.get(f"{URL}/top", params={"limit": 1}).json()["items"]) == 1
