import { expect, test, vi } from "vitest";

import { loadNextPage, startFeed } from "@/lib/feed";
import { formatPublishedAt } from "@/lib/format";
import { article, page } from "./helpers";

const ids = (feed: { articles: { id: string }[] }) => feed.articles.map((a) => a.id);

test("adds the next page after the current one", async () => {
  const fetchPage = vi.fn().mockResolvedValue(page(["c"], 2, false));
  const feed = await loadNextPage(startFeed(page(["a", "b"], 0, true)), fetchPage);
  expect(fetchPage).toHaveBeenCalledExactlyOnceWith(2);
  expect(ids(feed)).toEqual(["a", "b", "c"]);
  expect(feed.hasMore).toBe(false);
});

test("nothing repeats, goes missing or lands out of order when new articles arrive between pages", async () => {
  const at = (id: string, hour: number) => article(id, { published_at: `2026-12-20T${hour}:00:00Z` });
  let all = [at("a", 15), at("b", 14), at("c", 13), at("d", 12), at("e", 11)];
  const fetchPage = async (offset: number) => ({
    items: all.slice(offset, offset + 2), limit: 2, offset, has_more: offset + 2 < all.length,
  });
  let feed = startFeed(await fetchPage(0));
  // The next page now holds one new article and one repeat, and nothing older.
  all = [at("x", 18), at("y", 17), at("z", 16), ...all];
  while (feed.hasMore) feed = await loadNextPage(feed, fetchPage);
  expect(ids(feed)).toEqual(["a", "b", "c", "d", "e"]);
});

test("undated articles are placed by when they were collected", async () => {
  const undated = article("u", { published_at: null, collected_at: "2026-12-20T08:00:00Z" });
  const next = { ...page([], 1, false), items: [undated] };
  const feed = await loadNextPage(startFeed(page(["a"], 0, true)), async () => next);
  expect(ids(feed)).toEqual(["a", "u"]);
});

test("gives up on an API that never moves on", async () => {
  const fetchPage = vi.fn().mockResolvedValue(page([], 0, true));
  await loadNextPage(startFeed(page(["a"], 0, true)), fetchPage);
  expect(fetchPage).toHaveBeenCalledTimes(5);
});

test("times are shown in Kerala's timezone", () => {
  expect(formatPublishedAt("2026-12-20T20:30:00Z")).toMatch(/21.*2:00/); // next day, 2 AM IST
});
