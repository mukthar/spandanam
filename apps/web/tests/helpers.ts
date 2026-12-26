import type { Article, Story, StoryPage } from "@spandanam/shared-types/articles";

export function article(id: string, changes: Partial<Article> = {}): Article {
  return {
    id,
    title: `വാർത്ത ${id}`,
    description: null,
    original_url: `https://publisher.example/${id}`,
    language: "ml",
    image_url: null,
    published_at: "2026-12-20T08:30:00Z",
    collected_at: "2026-12-20T08:35:00Z",
    source: { id: "s1", name: "മാതൃക", website_url: null },
    ...changes,
  };
}

/** A story whose main article is `id`, followed by any others. */
export function story(id: string, ...others: Article[]): Story {
  const articles = [article(id), ...others];
  return { id: `story-${id}`, source_count: new Set(articles.map((a) => a.source.id)).size, articles };
}

export function page(ids: string[], next_cursor: string | null): StoryPage {
  return { items: ids.map((id) => story(id)), next_cursor };
}
