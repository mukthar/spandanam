import { expect, test, vi } from "vitest";

import { loadNextPage, startFeed, type Feed } from "@/lib/feed";
import { formatPublishedAt } from "@/lib/format";
import { article, page, story } from "./helpers";

const ids = (feed: Feed) => feed.stories.map((s) => s.articles[0].id);

test("adds the next page after the current one", async () => {
  const fetchPage = vi.fn().mockResolvedValue(page(["c"], null));
  const feed = await loadNextPage(startFeed([], page(["a", "b"], "after-b")), fetchPage);
  expect(fetchPage).toHaveBeenCalledExactlyOnceWith("after-b");
  expect(ids(feed)).toEqual(["a", "b", "c"]);
  expect(feed.nextCursor).toBeNull();
});

test("a top story is not repeated below, on any page", async () => {
  const feed = startFeed([story("a"), story("c")], page(["a", "b"], "after-b"));
  expect(ids(feed)).toEqual(["b"]);
  expect(ids(await loadNextPage(feed, async () => page(["c", "d"], null)))).toEqual(["b", "d"]);
});

test("an article already shown inside a story does not come back as its own story", async () => {
  const first = { items: [story("a", article("b"))], next_cursor: "after-a" };
  expect(ids(await loadNextPage(startFeed([], first), async () => page(["b", "c"], null)))).toEqual(["a", "c"]);
});

test("skips a page that has nothing new", async () => {
  const fetchPage = vi.fn().mockResolvedValueOnce(page(["a"], "2")).mockResolvedValueOnce(page(["b"], null));
  const feed = await loadNextPage(startFeed([], page(["a"], "1")), fetchPage);
  expect(ids(feed)).toEqual(["a", "b"]);
});

test("gives up on an API that never moves on", async () => {
  const fetchPage = vi.fn().mockResolvedValue(page([], "same"));
  await loadNextPage(startFeed([], page(["a"], "same")), fetchPage);
  expect(fetchPage).toHaveBeenCalledTimes(5);
});

test("times are shown in Kerala's timezone", () => {
  expect(formatPublishedAt("2026-12-20T20:30:00Z")).toMatch(/21.*2:00/); // next day, 2 AM IST
});
