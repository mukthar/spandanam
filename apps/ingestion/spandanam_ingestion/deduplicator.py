"""Drops entries that are already known (SP-015).

This only saves work. The database's unique (source_id, normalized_url) constraint decides, so
two runs racing each other still can't store an article twice (see persistence.insert_articles).
Similar headlines, and the same story from another publisher, are never treated as duplicates.
"""
import uuid
from collections.abc import Iterable

from sqlalchemy import Text, any_, cast, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Session

from app.models import Article
from spandanam_ingestion.normalizer import NormalizedArticle


def drop_known(session: Session, source_id: uuid.UUID,
               articles: Iterable[NormalizedArticle]) -> list[NormalizedArticle]:
    first_seen: dict[str, NormalizedArticle] = {}
    for article in articles:
        first_seen.setdefault(article.normalized_url, article)
    urls = cast(list(first_seen), ARRAY(Text))  # one parameter, however long the feed is
    known = set(session.scalars(
        select(Article.normalized_url)
        .where(Article.source_id == source_id, Article.normalized_url == any_(urls))))
    return [article for url, article in first_seen.items() if url not in known]
