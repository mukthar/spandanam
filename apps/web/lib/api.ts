import type { Story, StoryPage } from "@spandanam/shared-types/articles";

import { API_BASE_URL } from "@/lib/api-base";

const PAGE_SIZE = 30;
const TIMEOUT_MS = 10_000;

async function get<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}/api/v1/stories${path}`, {
    cache: "no-store",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!response.ok) throw new Error(`The stories API answered ${response.status}`);
  return response.json();
}

/** One page of the public feed. Used by the server for the first page and by the browser after that. */
export function fetchStories(cursor: string | null): Promise<StoryPage> {
  return get(`?limit=${PAGE_SIZE}${cursor === null ? "" : `&cursor=${encodeURIComponent(cursor)}`}`);
}

/** The stories that most publishers cover. */
export async function fetchTopStories(): Promise<Story[]> {
  return (await get<{ items: Story[] }>("/top")).items;
}
