import type { Article, ArticlePage } from "@spandanam/shared-types/articles";

export function article(id: string, changes: Partial<Article> = {}): Article {
  return {
    id,
    title: `വാർത്ത ${id}`,
    description: null,
    original_url: `https://publisher.example/${id}`,
    language: "ml",
    published_at: "2026-12-20T08:30:00Z",
    collected_at: "2026-12-20T08:35:00Z",
    source: { id: "s1", name: "മാതൃക", website_url: null },
    ...changes,
  };
}

export function page(ids: string[], offset: number, has_more: boolean): ArticlePage {
  return { items: ids.map((id) => article(id)), limit: 30, offset, has_more };
}
