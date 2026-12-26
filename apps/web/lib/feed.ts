import type { Story, StoryPage } from "@spandanam/shared-types/articles";

export interface Feed {
  top: Story[];
  stories: Story[];
  nextCursor: string | null;
}

// Stops a misbehaving API from keeping one click busy for ever.
const MAX_REQUESTS = 5;

/** Leaves out stories whose main article is already on the page, under Top stories or in another story. */
function unseen(page: StoryPage, shown: Story[]): Story[] {
  const ids = new Set(shown.flatMap((story) => story.articles.map((article) => article.id)));
  return page.items.filter((story) => !ids.has(story.articles[0].id));
}

export function startFeed(top: Story[], page: StoryPage): Feed {
  return { top, stories: unseen(page, top), nextCursor: page.next_cursor };
}

/**
 * The feed with its next page added. A page with nothing new in it is skipped.
 *
 * Stories can be regrouped between two pages, so an article can come back as part of another story.
 */
export async function loadNextPage(feed: Feed, fetchPage: (cursor: string) => Promise<StoryPage>): Promise<Feed> {
  const { top, stories } = feed;
  let { nextCursor } = feed;
  for (let request = 0; request < MAX_REQUESTS && nextCursor !== null; request++) {
    const page = await fetchPage(nextCursor);
    nextCursor = page.next_cursor;
    const added = unseen(page, [...top, ...stories]);
    if (added.length > 0) return { top, stories: [...stories, ...added], nextCursor };
  }
  return { top, stories, nextCursor };
}
