import type { Article, ArticlePage } from "@spandanam/shared-types/articles";

export interface Feed {
  articles: Article[];
  nextOffset: number;
  hasMore: boolean;
}

// Stops a misbehaving API from keeping one click busy for ever.
const MAX_REQUESTS = 5;

export function startFeed(page: ArticlePage): Feed {
  return { articles: page.items, nextOffset: page.offset + page.items.length, hasMore: page.has_more };
}

/** What the API sorts by: undated articles count from when they were collected. */
const sortTime = (article: Article) => Date.parse(article.published_at ?? article.collected_at);

/**
 * The feed with its next page added.
 *
 * Articles collected since the last page push older ones down, so a page can start with articles
 * that are already shown, or that belong above them. Both are left out (the new ones appear on
 * reload), and a page with nothing else in it is skipped. Nothing older is missed, because new
 * articles only ever move the rest to a higher offset.
 */
export async function loadNextPage(feed: Feed, fetchPage: (offset: number) => Promise<ArticlePage>): Promise<Feed> {
  const { articles } = feed;
  const shown = new Set(articles.map((article) => article.id));
  const lastTime = articles.length > 0 ? sortTime(articles[articles.length - 1]) : Infinity;
  let { nextOffset, hasMore } = feed;
  for (let request = 0; request < MAX_REQUESTS && hasMore; request++) {
    const page = await fetchPage(nextOffset);
    nextOffset += page.items.length;
    hasMore = page.has_more;
    const older = page.items.filter((article) => !shown.has(article.id) && sortTime(article) <= lastTime);
    if (older.length > 0) return { articles: [...articles, ...older], nextOffset, hasMore };
  }
  return { articles, nextOffset, hasMore };
}
