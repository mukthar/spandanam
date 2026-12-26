"""Grouping articles about the same story. Every headline here is invented."""
import uuid
from datetime import UTC, datetime, timedelta

from ingestion_support import db, migrated_url, serve, source  # noqa: F401
from sqlalchemy import select, update

from app.models import Article, NewsSource, RunStatus
from spandanam_ingestion import runner, story_grouping
from spandanam_ingestion.story_grouping import Candidate, group, group_recent, pieces

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
ONE, TWO, THREE = (uuid.uuid4() for _ in range(3))

# The same story in three wordings, with different endings, word order and spelling of chillu letters.
BRIDGE = ["പുഴയിലെ പഴയ പാലം തകർന്നു; മൂന്ന് തൊഴിലാളികൾക്ക് പരിക്ക്",
          "പഴയ പാലം തകര്\u200dന്ന് മൂന്ന് തൊഴിലാളികള്\u200dക്ക് പരിക്കേറ്റു",
          "മൂന്ന് തൊഴിലാളികൾക്ക് പരിക്കേറ്റത് പുഴയിലെ പാലം തകർന്ന്"]
OTHERS = ["സ്കൂൾ കലോത്സവത്തിന് നാളെ തിരിതെളിയും", "നെല്ല് സംഭരണ വില വർധിപ്പിക്കാൻ ശുപാർശ",
          "ഫുട്ബോൾ ലീഗിൽ ആതിഥേയർക്ക് തുടർച്ചയായ നാലാം ജയം", "മെട്രോ സർവീസ് രാത്രി പതിനൊന്ന് വരെ നീട്ടി"]


def candidate(title, publisher=ONE, at=NOW, description=None):
    return Candidate(publisher, title, description, at)


def test_both_spellings_of_a_chillu_give_the_same_pieces():
    assert pieces("തൊഴിലാളികള്\u200d") == pieces("തൊഴിലാളികൾ")
    assert pieces("വാർത്ത, Metro!") == pieces("വാർത്ത metro")


def test_the_same_story_in_other_words_is_one_group():
    articles = [candidate(BRIDGE[0], ONE), candidate(OTHERS[0], ONE), candidate(BRIDGE[1], TWO),
                candidate(OTHERS[1], TWO), candidate(BRIDGE[2], THREE), candidate(OTHERS[2], THREE),
                candidate(OTHERS[3], TWO)]
    assert group(articles) == [[0, 2, 4]]


def test_one_publisher_alone_is_never_a_group():
    assert group([candidate(title) for title in BRIDGE]) == []


def test_a_similar_headline_days_later_is_another_story():
    later = NOW + story_grouping.MAX_GAP + timedelta(minutes=1)
    assert group([candidate(BRIDGE[0], ONE), candidate(BRIDGE[0], TWO, at=later)]) == []


def test_nothing_to_group():
    assert group([]) == []
    assert group([candidate("!!!", ONE), candidate("???", TWO)]) == []


def add(session, publisher, title, at):
    article = Article(id=uuid.uuid4(), source_id=publisher, title=title, original_url="https://x.example",
                      normalized_url=uuid.uuid4().hex, published_at=at, collected_at=at)
    session.add(article)
    session.flush()
    return article


def publishers(session, count=2):
    rows = [NewsSource(id=uuid.uuid4(), code=uuid.uuid4().hex, name="P", feed_url="https://x.example")
            for _ in range(count)]
    session.add_all(rows)
    session.flush()
    return [row.id for row in rows]


def test_stories_are_stored_kept_and_corrected(db):
    with db() as session:
        one, two = publishers(session)
        first = add(session, one, BRIDGE[0], NOW - timedelta(hours=2))
        second = add(session, two, BRIDGE[1], NOW)
        alone = add(session, two, OTHERS[0], NOW)
        alone.story_id = uuid.uuid4()  # left over from an earlier run
        session.flush()
        assert group_recent(session, NOW) == 1
        session.expire_all()
        assert (first.story_id, second.story_id, alone.story_id) == (first.id, first.id, None)

        # Half out of the window: the story is still read whole. Fully out of it: left alone.
        for later in (story_grouping.WINDOW - timedelta(hours=1), story_grouping.WINDOW * 2):
            group_recent(session, NOW + later)
            session.expire_all()
            assert first.story_id == second.story_id == first.id


def feed(title, link):
    return (f'<rss version="2.0"><channel><title>t</title><item><title>{title}</title><link>{link}</link></item>'
            "</channel></rss>").encode()


SOURCES = [source("one"), source("two")]
FEEDS = {"https://one.example/feed": feed(BRIDGE[0], "https://one.example/1"),
         "https://two.example/feed": feed(BRIDGE[1], "https://two.example/1")}


def test_a_run_groups_what_it_collected(db):
    assert runner.run_ingestion(SOURCES, fetch=serve(FEEDS)).status == RunStatus.SUCCEEDED
    with db() as session:
        story_ids = session.scalars(select(Article.story_id)).all()
    assert len(story_ids) == 2 and len(set(story_ids)) == 1 and story_ids[0] is not None


def test_a_grouping_failure_does_not_fail_the_run(db, monkeypatch):
    def broken(session, now):
        session.execute(update(Article).values(title="half done"))
        raise RuntimeError("bug")

    monkeypatch.setattr(runner, "group_recent", broken)
    assert runner.run_ingestion(SOURCES, fetch=serve(FEEDS)).status == RunStatus.SUCCEEDED
    with db() as session:
        assert set(session.scalars(select(Article.title))) == {BRIDGE[0], BRIDGE[1]}
