/** Public article responses. Mirrors apps/api/app/schemas/articles.py; change both together. */

export interface ArticleSource {
  id: string;
  name: string;
  website_url: string | null;
}

export interface Article {
  id: string;
  title: string;
  /** Plain text, never HTML. */
  description: string | null;
  original_url: string;
  language: string | null;
  /** UTC, ISO 8601. Null when the publisher gave no usable date. */
  published_at: string | null;
  /** UTC, ISO 8601. */
  collected_at: string;
  source: ArticleSource;
}

export interface ArticlePage {
  items: Article[];
  limit: number;
  offset: number;
  has_more: boolean;
}
