import type { ArticlePage } from "@spandanam/shared-types/articles";

import { API_BASE_URL } from "@/lib/api-base";

export const PAGE_SIZE = 30;
const TIMEOUT_MS = 10_000;

/** One page of the public feed. Used by the server for the first page and by the browser after that. */
export async function fetchArticles(offset: number): Promise<ArticlePage> {
  const response = await fetch(`${API_BASE_URL}/api/v1/articles?limit=${PAGE_SIZE}&offset=${offset}`, {
    cache: "no-store",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!response.ok) throw new Error(`The articles API answered ${response.status}`);
  return response.json();
}
