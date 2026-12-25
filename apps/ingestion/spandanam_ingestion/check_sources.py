"""Try every feed in sources.yaml once, without touching the database (SP-011).

    python -m spandanam_ingestion.check_sources

Run it by hand after changing sources.yaml. It contacts the real publishers, so never run it
from automated tests.
"""
import sys

from app.core.config import SettingsError
from app.models.base import utcnow
from spandanam_ingestion.errors import SourceConfigError, SourceError
from spandanam_ingestion.fetcher import fetch_feed
from spandanam_ingestion.normalizer import normalize_entry
from spandanam_ingestion.parser import parse_feed
from spandanam_ingestion.sources import SourceConfig, load_sources


def check(source: SourceConfig) -> str:
    response = fetch_feed(source.feed_url)
    feed = parse_feed(response.content, content_type=response.content_type, url=response.url)
    articles = [a for e in feed.entries
                if (a := normalize_entry(e, source_language=source.language, now=utcnow()))]
    if not articles:
        raise SourceError("The feed has no usable articles")
    dates = [a.published_at for a in articles if a.published_at]
    newest = max(dates).strftime("%Y-%m-%d %H:%M UTC") if dates else "no dates"
    return f"{len(articles)} articles, {len(articles) - len(dates)} undated, newest {newest}"


def main() -> int:
    try:
        sources = load_sources()
    except (SettingsError, SourceConfigError) as exc:
        print(f"check_sources: {exc}", file=sys.stderr)
        return 2
    failures = 0
    for source in sources:
        try:
            print(f"ok    {source.id}: {check(source)}")
        except SourceError as exc:
            failures += 1
            print(f"FAIL  {source.id}: {exc}")
    print(f"{len(sources) - failures} of {len(sources)} feeds work")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
