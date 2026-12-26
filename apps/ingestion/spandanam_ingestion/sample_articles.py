"""Invented articles for looking at the feed without contacting any real publisher.

    python -m spandanam_ingestion.sample_articles            # add them; safe to repeat
    python -m spandanam_ingestion.sample_articles --clear    # remove them again

Nothing here is fetched and no story is real. The sample publishers are named as samples, are
disabled, and link to example.com. Development only: refused when APP_ENV=production.
"""
import argparse
import sys
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import SettingsError, get_ingestion_settings
from app.core.database import get_sessionmaker
from app.models import Article, IngestionSourceLog, NewsSource
from spandanam_ingestion.normalizer import NormalizedArticle
from spandanam_ingestion.persistence import insert_articles
from spandanam_ingestion.story_grouping import group_recent

SITE = "https://example.com"
SOURCES = {  # code: (name, language)
    "sample_malayalam": ("മാതൃകാ വാർത്ത (സാമ്പിൾ)", "ml"),
    "sample_malayalam_two": ("രണ്ടാം മാതൃക (സാമ്പിൾ)", "ml"),
    "sample_english": ("Sample News", "en"),
}

# (source, headline, description). They cover the awkward cases: conjuncts, chillu letters,
# quotes and dashes, a very long headline, no description, English among Malayalam, and one story
# that two publishers word differently.
FEATURED = [
    ("sample_malayalam", "സംസ്ഥാനത്ത് ശക്തമായ മഴയ്ക്ക് സാധ്യത; അഞ്ച് ജില്ലകളിൽ മഞ്ഞ അലർട്ട്",
     "മലയോര മേഖലകളിൽ താമസിക്കുന്നവർ ജാഗ്രത പാലിക്കണമെന്ന് മുന്നറിയിപ്പ്. ഇത് സാമ്പിൾ വാർത്തയാണ്."),
    ("sample_english", "Kochi Water Metro adds two new terminals to its island route",
     "The new stops are expected to shorten the commute for island residents. This is a sample story."),
    ("sample_malayalam", "‘വായനയാണ് ലഹരി’ — ഗ്രന്ഥശാലകളിൽ പുതിയ പദ്ധതിയുമായി വിദ്യാർത്ഥികൾ", None),
    ("sample_malayalam",
     "കൃഷിഭവനുകളുടെ നേതൃത്വത്തിൽ സംഘടിപ്പിച്ച കാർഷികോത്സവത്തിൽ നൂറിലധികം പരമ്പരാഗത നെൽവിത്തുകൾ "
     "പ്രദർശിപ്പിച്ചു; സന്ദർശകരുടെ വൻ തിരക്ക്, മൂന്ന് ദിവസം കൂടി നീട്ടാൻ സംഘാടകസമിതിയുടെ തീരുമാനം",
     "വിത്തുകൾ കർഷകർക്ക് സൗജന്യമായി കൈമാറുമെന്ന് സംഘാടകർ അറിയിച്ചു. ഇത് സാമ്പിൾ വാർത്തയാണ്."),
    ("sample_english", "State school arts festival: organisers publish the full schedule", None),
    ("sample_malayalam", "ക്ഷേത്രോത്സവത്തിന് കൊടിയേറി; ജ്യോതിശ്ശാസ്ത്ര പ്രദർശനവും ഒരുക്കി",
     "രാത്രി എട്ടിന് സാംസ്കാരിക സമ്മേളനം. ഇത് സാമ്പിൾ വാർത്തയാണ്."),
    ("sample_malayalam_two", "ശക്തമായ മഴ: സംസ്ഥാനത്ത് അഞ്ച് ജില്ലകളില്‍ മഞ്ഞ അലര്‍ട്ട് പ്രഖ്യാപിച്ചു",
     "മലയോര മേഖലകളിൽ ജാഗ്രത വേണമെന്ന് മുന്നറിയിപ്പ്. ഇത് സാമ്പിൾ വാർത്തയാണ്."),
]
PLACES = ["തിരുവനന്തപുരം", "കൊല്ലം", "പത്തനംതിട്ട", "ആലപ്പുഴ", "കോട്ടയം", "ഇടുക്കി", "എറണാകുളം",
          "തൃശ്ശൂർ", "പാലക്കാട്", "മലപ്പുറം", "കോഴിക്കോട്", "വയനാട്", "കണ്ണൂർ", "കാസർകോട്"]
TOPICS = [
    ("പുസ്തകോത്സവത്തിന് തുടക്കം", "നൂറോളം പ്രസാധകർ പങ്കെടുക്കുന്നു. ഇത് സാമ്പിൾ വാർത്തയാണ്."),
    ("നവീകരിച്ച ബസ് സ്റ്റാൻഡ് തുറന്നു", None),
    ("സ്കൂൾ കായികമേള നാളെ മുതൽ", "മൂന്ന് ദിവസം നീളുന്ന മേളയിൽ മൂവായിരം വിദ്യാർത്ഥികൾ. ഇത് സാമ്പിൾ വാർത്തയാണ്."),
    ("കുടിവെള്ള പദ്ധതിയുടെ ആദ്യഘട്ടം പൂർത്തിയായി", None),
    ("ചലച്ചിത്രോത്സവത്തിൽ വൻ ജനത്തിരക്ക്", "സമാപന സമ്മേളനം ഞായറാഴ്ച. ഇത് സാമ്പിൾ വാർത്തയാണ്."),
]
UNDATED = 7  # this one has no publication time


def build(now: datetime) -> list[tuple[str, NormalizedArticle]]:
    """77 articles as (source code, article), newest first, spread over about two days."""
    stories = FEATURED + [("sample_malayalam", f"{place}: {headline}", description)
                          for headline, description in TOPICS for place in PLACES]
    result = []
    for number, (code, title, description) in enumerate(stories):
        url = f"{SITE}/?sample={number}"
        result.append((code, NormalizedArticle(
            title=title, description=description, original_url=url, normalized_url=url,
            language=SOURCES[code][1],
            published_at=None if number == UNDATED else now - timedelta(minutes=5 + 37 * number))))
    return result


def _source_ids(session: Session) -> dict[str, uuid.UUID]:
    rows = session.execute(select(NewsSource.code, NewsSource.id).where(NewsSource.code.in_(SOURCES)))
    return {code: source_id for code, source_id in rows}


def add_samples(session: Session, now: datetime) -> int:
    """Add whatever is missing and return how many articles that was."""
    ids = _source_ids(session)
    for code, (name, language) in SOURCES.items():
        if code not in ids:
            source = NewsSource(id=uuid.uuid4(), code=code, name=name, feed_url=f"{SITE}/{code}",
                                website_url=SITE, language=language, is_enabled=False)
            session.add(source)
            ids[code] = source.id
    session.flush()
    samples = build(now)
    added = sum(insert_articles(session, ids[code], [a for c, a in samples if c == code], now) for code in SOURCES)
    group_recent(session, now)
    return added


def clear_samples(session: Session) -> int:
    """Remove the sample publishers and their articles. Nothing else is touched."""
    ids = list(_source_ids(session).values())
    removed = session.execute(delete(Article).where(Article.source_id.in_(ids))).rowcount
    session.execute(delete(IngestionSourceLog).where(IngestionSourceLog.source_id.in_(ids)))
    session.execute(delete(NewsSource).where(NewsSource.id.in_(ids)))
    return removed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Add or remove invented sample articles (development only).")
    parser.add_argument("--clear", action="store_true", help="remove the sample articles")
    args = parser.parse_args(argv)
    try:
        if get_ingestion_settings().app_env == "production":
            print("sample_articles: refused, because APP_ENV=production", file=sys.stderr)
            return 2
        with get_sessionmaker().begin() as session:
            count = clear_samples(session) if args.clear else add_samples(session, datetime.now(UTC))
    except SettingsError as exc:
        print(f"sample_articles: {exc}", file=sys.stderr)
        return 2
    print(f"{'Removed' if args.clear else 'Added'} {count} sample articles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
