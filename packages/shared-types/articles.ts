/** Public feed responses. Mirrors apps/api/app/schemas/articles.py and stories.py; change both together. */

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
  /** The publisher's own picture (http or https), named by the feed. Null when it names none. */
  image_url: string | null;
  /** UTC, ISO 8601. Null when the publisher gave no usable date. */
  published_at: string | null;
  /** UTC, ISO 8601. */
  collected_at: string;
  source: ArticleSource;
}

/** The same news from one or more publishers. */
export interface Story {
  id: string;
  source_count: number;
  /** Newest first, never empty. */
  articles: Article[];
}

export interface StoryPage {
  items: Story[];
  /** Pass it back to get the next page. Null on the last page. */
  next_cursor: string | null;
}
