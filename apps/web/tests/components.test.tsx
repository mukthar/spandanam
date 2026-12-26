import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { ArticleFeed } from "@/components/ArticleFeed";
import { ArticleItem } from "@/components/ArticleItem";
import { FeedError } from "@/components/FeedError";
import { fetchArticles } from "@/lib/api";
import { article, page } from "./helpers";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/lib/api", () => ({ fetchArticles: vi.fn() }));

beforeEach(() => vi.resetAllMocks());
afterEach(cleanup);

const MORE = { name: "കൂടുതൽ വാർത്തകൾ" };

test("shows the headline, publisher and time, and opens the publisher safely in a new tab", () => {
  // Conjuncts, a chillu, curly quotes and an old-style chillu spelled with a zero-width joiner.
  const title = "‘ക്ഷേത്രോത്സവം’ — വിദ്യാർത്ഥികൾ; അവന്\u200d പറഞ്ഞു";
  render(<ArticleItem article={article("1", { title })} />);
  const link = screen.getByRole("link");
  expect(link.firstChild?.textContent).toBe(title);
  expect(link.getAttribute("href")).toBe("https://publisher.example/1");
  expect(link.getAttribute("target")).toBe("_blank");
  expect(link.getAttribute("rel")).toBe("noopener noreferrer");
  expect(screen.getByText("മാതൃക")).toBeTruthy();
  expect(document.querySelector("time")?.dateTime).toBe("2026-12-20T08:30:00Z");
});

test("a missing date is stated and a missing description has no toggle", () => {
  render(<ArticleItem article={article("1", { published_at: null })} />);
  expect(screen.getByText("തീയതി ലഭ്യമല്ല")).toBeTruthy();
  expect(document.querySelector("time")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

test("the description expands and collapses, as text and never as HTML", async () => {
  render(<ArticleItem article={article("1", { description: "<b>വിവരണം</b>" })} />);
  expect(screen.queryByText("<b>വിവരണം</b>")).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "വിവരണം കാണുക" }));
  expect(screen.getByText("<b>വിവരണം</b>")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "വിവരണം മറയ്ക്കുക" }));
  expect(screen.queryByText("<b>വിവരണം</b>")).toBeNull();
});

test("a link that isn't http(s) is not clickable", () => {
  render(<ArticleItem article={article("1", { original_url: "javascript:alert(1)" })} />);
  expect(screen.queryByRole("link")).toBeNull();
  expect(screen.getByText("വാർത്ത 1")).toBeTruthy();
});

test("the headline carries its own language", () => {
  render(<ArticleItem article={article("1", { language: "en", title: "Metro opens" })} />);
  expect(screen.getByRole("heading").lang).toBe("en");
});

test("an empty feed says so", () => {
  render(<ArticleFeed firstPage={page([], 0, false)} />);
  expect(screen.getByText("ഇപ്പോൾ വാർത്തകളൊന്നുമില്ല")).toBeTruthy();
});

test("load more appends without repeats, then the button goes away", async () => {
  vi.mocked(fetchArticles).mockResolvedValue(page(["b", "c"], 2, false));
  render(<ArticleFeed firstPage={page(["a", "b"], 0, true)} />);
  await userEvent.click(screen.getByRole("button", MORE));
  await waitFor(() => expect(screen.getAllByRole("article")).toHaveLength(3));
  expect(screen.queryByRole("button", MORE)).toBeNull();
});

test("a double click loads one page only", async () => {
  let answer: (value: ReturnType<typeof page>) => void = () => {};
  vi.mocked(fetchArticles).mockReturnValue(new Promise((resolve) => (answer = resolve)));
  render(<ArticleFeed firstPage={page(["a"], 0, true)} />);
  await userEvent.dblClick(screen.getByRole("button", MORE));
  answer(page(["b"], 1, true));
  await waitFor(() => expect(screen.getAllByRole("article")).toHaveLength(2));
  expect(fetchArticles).toHaveBeenCalledTimes(1);
});

test("a failed page keeps the feed and can be retried", async () => {
  vi.mocked(fetchArticles).mockRejectedValueOnce(new Error("down")).mockResolvedValue(page(["b"], 1, false));
  render(<ArticleFeed firstPage={page(["a"], 0, true)} />);
  await userEvent.click(screen.getByRole("button", MORE));
  expect((await screen.findByRole("alert")).textContent).toContain("ലോഡ് ചെയ്യാനായില്ല");
  expect(screen.getAllByRole("article")).toHaveLength(1);
  await userEvent.click(screen.getByRole("button", MORE));
  await waitFor(() => expect(screen.getAllByRole("article")).toHaveLength(2));
  expect(screen.queryByRole("alert")).toBeNull();
});

test("the error state retries by asking the server again", async () => {
  render(<FeedError />);
  await userEvent.click(screen.getByRole("button", { name: "വീണ്ടും ശ്രമിക്കുക" }));
  expect(refresh).toHaveBeenCalledOnce();
});
