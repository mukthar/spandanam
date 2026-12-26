import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { FeedError } from "@/components/FeedError";
import { StoryFeed } from "@/components/StoryFeed";
import { StoryItem } from "@/components/StoryItem";
import { fetchStories } from "@/lib/api";
import { article, page, story } from "./helpers";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/lib/api", () => ({ fetchStories: vi.fn() }));

beforeEach(() => vi.resetAllMocks());
afterEach(cleanup);

const MORE = { name: "കൂടുതൽ വാർത്തകൾ" };

test("shows the headline, publisher and time, and opens the publisher safely in a new tab", () => {
  // Conjuncts, a chillu, curly quotes and an old-style chillu spelled with a zero-width joiner.
  const title = "‘ക്ഷേത്രോത്സവം’ — വിദ്യാർത്ഥികൾ; അവന്\u200d പറഞ്ഞു";
  render(<StoryItem story={{ ...story("1"), articles: [article("1", { title })] }} />);
  const link = screen.getByRole("link");
  expect(link.firstChild?.textContent).toBe(title);
  expect(link.getAttribute("href")).toBe("https://publisher.example/1");
  expect(link.getAttribute("target")).toBe("_blank");
  expect(link.getAttribute("rel")).toBe("noopener noreferrer");
  expect(screen.getByText("മാതൃക")).toBeTruthy();
  expect(document.querySelector("time")?.dateTime).toBe("2026-12-20T08:30:00Z");
});

test("a missing date is stated and a missing description has no toggle", () => {
  render(<StoryItem story={{ ...story("1"), articles: [article("1", { published_at: null })] }} />);
  expect(screen.getByText("തീയതി ലഭ്യമല്ല")).toBeTruthy();
  expect(document.querySelector("time")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});

test("the description expands and collapses, as text and never as HTML", async () => {
  render(<StoryItem story={{ ...story("1"), articles: [article("1", { description: "<b>വിവരണം</b>" })] }} />);
  expect(screen.queryByText("<b>വിവരണം</b>")).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "വിവരണം കാണുക" }));
  expect(screen.getByText("<b>വിവരണം</b>")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "വിവരണം മറയ്ക്കുക" }));
  expect(screen.queryByText("<b>വിവരണം</b>")).toBeNull();
});

test("a link that isn't http(s) is not clickable", () => {
  render(<StoryItem story={{ ...story("1"), articles: [article("1", { original_url: "javascript:alert(1)" })] }} />);
  expect(screen.queryByRole("link")).toBeNull();
  expect(screen.getByText("വാർത്ത 1")).toBeTruthy();
});

test("the headline carries its own language", () => {
  render(<StoryItem story={{ ...story("1"), articles: [article("1", { language: "en", title: "Metro opens" })] }} />);
  expect(screen.getByRole("heading", { level: 3 }).lang).toBe("en");
});

test("a story from several publishers shows one headline and lists the others on request", async () => {
  const other = article("2", { source: { id: "s2", name: "രണ്ടാം മാതൃക", website_url: null } });
  render(<StoryItem story={story("1", other)} />);
  expect(screen.getAllByRole("link")).toHaveLength(1);
  const toggle = screen.getByRole("button", { name: "2 മാധ്യമങ്ങളിൽ" });
  expect(toggle.getAttribute("aria-expanded")).toBe("false");
  await userEvent.click(toggle);
  expect(screen.getByText("രണ്ടാം മാതൃക")).toBeTruthy();
  expect(screen.getAllByRole("link")[1].getAttribute("href")).toBe("https://publisher.example/2");
  await userEvent.click(toggle);
  expect(screen.getAllByRole("link")).toHaveLength(1);
});

test("a story from one publisher has no list of others", () => {
  render(<StoryItem story={story("1")} />);
  expect(screen.queryByRole("button")).toBeNull();
});

const picture = () => document.querySelector("img");

test("a story shows the newest picture it has, then the next one, then none", () => {
  const others = ["2", "3"].map((id) => article(id, { image_url: `https://publisher.example/${id}.webp` }));
  render(<StoryItem story={story("1", ...others)} />);
  expect(picture()?.getAttribute("src")).toBe("https://publisher.example/2.webp");
  fireEvent.error(picture()!);
  expect(picture()?.getAttribute("src")).toBe("https://publisher.example/3.webp");
  fireEvent.error(picture()!);
  expect(picture()).toBeNull();
  expect(screen.getByText("വാർത്ത 1")).toBeTruthy();
});

test("a picture link that isn't http(s) is never loaded", () => {
  render(<StoryItem story={{ ...story("1"), articles: [article("1", { image_url: "data:image/png;base64,AA" })] }} />);
  expect(picture()).toBeNull();
});

test("top stories come first and are not repeated below", () => {
  render(<StoryFeed top={[story("b")]} firstPage={page(["a", "b"], null)} />);
  const top = within(screen.getByRole("region", { name: "പ്രധാന വാർത്തകൾ" }));
  expect(top.getAllByRole("article")).toHaveLength(1);
  expect(top.getByText("വാർത്ത b")).toBeTruthy();
  expect(screen.getAllByRole("article")).toHaveLength(2);
});

test("without top stories there is no such section", () => {
  render(<StoryFeed top={[]} firstPage={page(["a"], null)} />);
  expect(screen.queryByText("പ്രധാന വാർത്തകൾ")).toBeNull();
});

test("an empty feed says so", () => {
  render(<StoryFeed top={[]} firstPage={page([], null)} />);
  expect(screen.getByText("ഇപ്പോൾ വാർത്തകളൊന്നുമില്ല")).toBeTruthy();
});

test("load more appends without repeats, then the button goes away", async () => {
  vi.mocked(fetchStories).mockResolvedValue(page(["b", "c"], null));
  render(<StoryFeed top={[]} firstPage={page(["a", "b"], "1")} />);
  await userEvent.click(screen.getByRole("button", MORE));
  await waitFor(() => expect(screen.getAllByRole("article")).toHaveLength(3));
  expect(screen.queryByRole("button", MORE)).toBeNull();
});

test("a double click loads one page only", async () => {
  let answer: (value: ReturnType<typeof page>) => void = () => {};
  vi.mocked(fetchStories).mockReturnValue(new Promise((resolve) => (answer = resolve)));
  render(<StoryFeed top={[]} firstPage={page(["a"], "1")} />);
  await userEvent.dblClick(screen.getByRole("button", MORE));
  answer(page(["b"], "2"));
  await waitFor(() => expect(screen.getAllByRole("article")).toHaveLength(2));
  expect(fetchStories).toHaveBeenCalledTimes(1);
});

test("a failed page keeps the feed and can be retried", async () => {
  vi.mocked(fetchStories).mockRejectedValueOnce(new Error("down")).mockResolvedValue(page(["b"], null));
  render(<StoryFeed top={[]} firstPage={page(["a"], "1")} />);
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
