"""Groups articles about the same story across publishers, by comparing their wording.

Everything happens on this machine: no language model and no outside service. Each article becomes
a weighted set of four-letter pieces of its words. Malayalam joins words and adds many endings, so
pieces match where whole words don't. Pieces that few articles share count for more.

WINDOW, MAX_GAP and THRESHOLD were chosen by reading the groups they made from about 630 real
articles. A lower THRESHOLD joins different stories; a higher one splits a story up.

An article and its unique (source_id, normalized_url) are never changed or merged here. Only
articles.story_id is set, and it can be worked out again at any time.
"""
import heapq
import math
import unicodedata
import uuid
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.models import Article

WINDOW = timedelta(days=3)    # stories with nothing newer than this are left as they are
MAX_GAP = timedelta(hours=48)  # articles further apart than this never count as similar
THRESHOLD = 0.30              # how alike articles have to be, on average: 0 is unrelated, 1 is identical
PIECE = 4
DESCRIPTION_CHARS = 300
COMMON = 0.10                 # a piece found in more of the articles than this says nothing

# Old-style chillu letters, written as consonant + virama + joiner, and their single characters.
_CHILLUS = {"ണ്\u200d": "ൺ", "ന്\u200d": "ൻ", "ര്\u200d": "ർ", "ല്\u200d": "ൽ", "ള്\u200d": "ൾ", "ക്\u200d": "ൿ"}
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff"))


@dataclass(frozen=True)
class Candidate:
    source_id: uuid.UUID
    title: str
    description: str | None
    at: datetime


def pieces(value: str) -> Counter[str]:
    """How often each piece occurs. Two spellings of the same Malayalam letter give the same piece."""
    value = unicodedata.normalize("NFC", value)
    for old, new in _CHILLUS.items():
        value = value.replace(old, new)
    value = value.translate(_INVISIBLE).replace("ൻറ", "ന്റ").replace("ൌ", "ൗ").lower()
    # str.isalnum() is false for Malayalam vowel signs, so the Unicode category decides.
    words = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in value).split()
    found: Counter[str] = Counter()
    for word in words:
        word = "^" + word  # the start of a word carries more meaning than its ending
        found.update(word[i:i + PIECE] for i in range(max(1, len(word) - PIECE + 1)))
    return found


def _vectors(texts: list[str]) -> list[dict[str, float]]:
    counts = [pieces(text) for text in texts]
    spread = Counter(piece for count in counts for piece in count)
    limit = max(50, len(texts) * COMMON)
    result = []
    for count in counts:
        vector = {piece: (1 + math.log(n)) * math.log(1 + len(texts) / spread[piece])
                  for piece, n in count.items() if spread[piece] <= limit}
        length = math.sqrt(sum(weight * weight for weight in vector.values())) or 1.0
        result.append({piece: weight / length for piece, weight in vector.items()})
    return result


def _similarities(articles: Sequence[Candidate]) -> dict[tuple[int, int], float]:
    """(i, j) with i < j -> similarity. Half is the headline alone, half headline and description."""
    scores: dict[tuple[int, int], float] = defaultdict(float)
    for texts in ([a.title for a in articles],
                  [f"{a.title} {(a.description or '')[:DESCRIPTION_CHARS]}" for a in articles]):
        holders: dict[str, list[tuple[int, float]]] = defaultdict(list)
        for j, vector in enumerate(_vectors(texts)):
            row: dict[int, float] = defaultdict(float)
            for piece, weight in vector.items():
                for i, other in holders[piece]:
                    row[i] += weight * other
                holders[piece].append((j, weight))
            for i, score in row.items():
                if abs(articles[i].at - articles[j].at) <= MAX_GAP:
                    scores[i, j] += score / 2
    return scores


def group(articles: Sequence[Candidate]) -> list[list[int]]:
    """Positions of the articles in each story that at least two publishers cover.

    The two most similar groups are joined first, and only while their articles are similar on
    average. One article that resembles two stories therefore can't pull them together.
    """
    scores = _similarities(articles)
    linked = {i for pair, score in scores.items() if score >= THRESHOLD for i in pair}
    members = {i: [i] for i in linked}
    totals: dict[int, dict[int, float]] = {i: {} for i in linked}  # summed similarity between groups
    queue = []
    for (i, j), score in scores.items():
        if i in linked and j in linked:
            totals[i][j] = totals[j][i] = score
            if score >= THRESHOLD:
                queue.append((-score, i, j))
    heapq.heapify(queue)
    next_id = len(articles)
    while queue:
        _, a, b = heapq.heappop(queue)
        if a not in members or b not in members:
            continue  # one of them has been joined to another group since
        new, next_id = next_id, next_id + 1
        members[new] = members.pop(a) + members.pop(b)
        joined = Counter(totals.pop(a))
        joined.update(totals.pop(b))
        totals[new] = {}
        for other, total in joined.items():
            if other not in members:
                continue
            totals[other].pop(a, None)
            totals[other].pop(b, None)
            totals[new][other] = totals[other][new] = total
            average = total / (len(members[new]) * len(members[other]))
            if average >= THRESHOLD:
                heapq.heappush(queue, (-average, other, new))
    return [sorted(story) for story in members.values()
            if len({articles[i].source_id for i in story}) > 1]


def group_recent(session: Session, now: datetime) -> int:
    """Work out the recent stories again and return how many there are. The caller owns the transaction."""
    at = func.coalesce(Article.published_at, Article.collected_at)
    recent = at >= now - WINDOW
    # A story that has begun to leave the window is still read whole, so it doesn't fall apart.
    unfinished = select(Article.story_id).where(recent, Article.story_id.is_not(None))
    rows = session.execute(
        select(Article.id, Article.source_id, Article.title, Article.description, Article.story_id, at.label("at"))
        .where(or_(recent, Article.story_id.in_(unfinished)))
        .order_by(at, Article.collected_at, Article.id)).all()
    stories = group([Candidate(row.source_id, row.title, row.description, row.at) for row in rows])
    story_ids = {rows[i].id: rows[story[0]].id for story in stories for i in story}  # named after its first article
    changed = [{"id": row.id, "story_id": story_ids.get(row.id)} for row in rows
               if row.story_id != story_ids.get(row.id)]
    if changed:
        session.execute(update(Article), changed)
    return len(stories)
