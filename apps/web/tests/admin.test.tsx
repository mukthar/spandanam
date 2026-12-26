import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { IngestionRun, SourceStatus } from "@spandanam/shared-types/admin";

import { AdminDashboard } from "@/components/admin/AdminDashboard";
import { LoginForm } from "@/components/admin/LoginForm";
import { SignOutButton } from "@/components/admin/SignOutButton";

const replace = vi.fn();
const router = { replace }; // the real router is the same object on every render
vi.mock("next/navigation", () => ({ useRouter: () => router }));

type Answer = { status?: number; body?: unknown };
let answers: Record<string, () => Answer>;
let requests: { method: string; path: string; body?: string }[];

const RUN: IngestionRun = {
  id: "r1", status: "partial", started_at: "2026-12-20T20:30:00Z", completed_at: "2026-12-20T20:31:00Z",
  articles_found: 7, articles_inserted: 4, duplicates_skipped: 3, error_count: 1,
};
const SOURCE: SourceStatus = {
  code: "one", name: "മാതൃക", feed_url: "https://one.example/rss", website_url: null, language: "ml",
  enabled: true, last_attempt_at: "2026-12-20T20:30:00Z", last_success_at: null, last_error: "Timed out",
};

beforeEach(() => {
  replace.mockReset();
  requests = [];
  answers = {
    "/dashboard": () => ({ body: { articles_total: 1234, articles_last_24h: 56, latest_run: RUN } }),
    "/sources": () => ({ body: { items: [SOURCE] } }),
    "/ingestion-runs": () => ({ body: { items: [RUN] } }),
    "/ingestion-logs": () => ({
      body: { items: [{ id: "l1", run_id: "r1", source: { code: "one", name: "മാതൃക" }, status: "failed",
        articles_found: 0, articles_inserted: 0, error_message: "HTTP 503", attempted_at: "2026-12-20T20:30:00Z" }] },
    }),
  };
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    const path = url.replace("/api/v1/admin", "").split("?")[0];
    requests.push({ method: init?.method ?? "GET", path, body: init?.body as string });
    const answer = answers[path]();
    return new Response(answer.status === 204 ? null : JSON.stringify(answer.body ?? {}), { status: answer.status ?? 200 });
  });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

async function signInWith(email: string, password: string) {
  render(<LoginForm />);
  if (email) await userEvent.type(screen.getByLabelText("Email"), email);
  if (password) await userEvent.type(screen.getByLabelText("Password"), password);
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
}

test("a successful sign-in opens the dashboard", async () => {
  answers["/login"] = () => ({ body: { id: "a", email: "admin@example.test" } });
  await signInWith("admin@example.test", "secret");
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/admin"));
  expect(JSON.parse(requests[0].body!)).toEqual({ email: "admin@example.test", password: "secret" });
});

test("empty fields are pointed out without asking the API", async () => {
  await signInWith("", "");
  expect(screen.getByText("Enter your email.")).toBeTruthy();
  expect(screen.getByText("Enter your password.")).toBeTruthy();
  expect(document.activeElement).toBe(screen.getByLabelText("Email"));
  expect(requests).toEqual([]);
});

test.each([
  [401, "The email or password is incorrect."],
  [403, "ALLOWED_ORIGINS"],
  [429, "Too many attempts"],
  [503, "isn't working right now"],
])("a sign-in that fails with %i says what to do", async (status, message) => {
  answers["/login"] = () => ({ status });
  await signInWith("admin@example.test", "wrong");
  expect((await screen.findByRole("alert")).textContent).toContain(message);
  expect(replace).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: "Sign in" }).getAttribute("aria-disabled")).toBe("false");
});

test("the dashboard shows totals, sources, runs and errors", async () => {
  render(<AdminDashboard />);
  expect(await screen.findByText("1,234")).toBeTruthy();
  expect(screen.getByText("56 collected in the last 24 hours")).toBeTruthy();
  const sources = within(screen.getByRole("region", { name: "Sources" }));
  expect(sources.getByText("മാതൃക").lang).toBe("ml");
  expect(sources.getByText("On")).toBeTruthy();
  expect(sources.getByText("Never")).toBeTruthy(); // no success yet
  expect(sources.getByText("Timed out")).toBeTruthy();
  expect(sources.getByText(/21 Dec 2026/)).toBeTruthy(); // Kerala's date, not UTC's
  expect(within(screen.getByRole("region", { name: "Recent runs" })).getByText("Some sources failed")).toBeTruthy();
  expect(within(screen.getByRole("region", { name: "Recent errors" })).getByText("HTTP 503")).toBeTruthy();
});

test("a new installation has useful empty states", async () => {
  answers["/dashboard"] = () => ({ body: { articles_total: 0, articles_last_24h: 0, latest_run: null } });
  answers["/sources"] = () => ({ body: { items: [{ ...SOURCE, enabled: false }] } });
  answers["/ingestion-runs"] = answers["/ingestion-logs"] = () => ({ body: { items: [] } });
  render(<AdminDashboard />);
  expect(await screen.findByText("None yet")).toBeTruthy();
  expect(screen.getByText(/No runs yet/)).toBeTruthy();
  expect(screen.getByText("No source has failed.")).toBeTruthy();
  expect(screen.getByText("Every source is switched off")).toBeTruthy();
});

test("one part failing leaves the rest, and can be retried", async () => {
  const working = answers["/sources"];
  answers["/sources"] = () => ({ status: 500 });
  render(<AdminDashboard />);
  expect(await screen.findByText("This could not be loaded")).toBeTruthy();
  expect(screen.getByText("1,234")).toBeTruthy();
  answers["/sources"] = working;
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Timed out")).toBeTruthy();
  expect(screen.queryByText("This could not be loaded")).toBeNull();
});

test("an ended session goes back to the sign-in page", async () => {
  answers["/dashboard"] = () => ({ status: 401 });
  render(<AdminDashboard />);
  await waitFor(() => expect(replace).toHaveBeenCalledWith("/admin/login"));
});

async function refreshWith(started: Answer, statuses: IngestionRun["status"][]) {
  vi.useFakeTimers({ shouldAdvanceTime: true, advanceTimeDelta: 200 });
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
  render(<AdminDashboard />);
  await screen.findByText("1,234");
  answers["/ingestion/refresh"] = () => started;
  answers["/ingestion-runs"] = () => ({
    body: { items: [{ ...RUN, id: "r2", status: statuses.length > 1 ? statuses.shift() : statuses[0] }] },
  });
  await user.dblClick(screen.getByRole("button", { name: "Refresh now" }));
}

test("a refresh is followed to its end and the dashboard reloads", async () => {
  await refreshWith({ status: 202, body: { run_id: "r2" } }, ["running", "running", "partial"]);
  expect(await screen.findByText("Refresh started. Checking the sources…")).toBeTruthy();
  expect(await screen.findByText("Refresh finished: 4 new articles, 3 already known. 1 source failed.",
    {}, { timeout: 5000 })).toBeTruthy();
  expect(requests.filter((r) => r.path === "/ingestion/refresh")).toHaveLength(1); // despite the double click
  expect(requests.filter((r) => r.path === "/dashboard").length).toBeGreaterThanOrEqual(3);
  expect(screen.getByRole("button", { name: "Refresh now" })).toBeTruthy();
});

test("a refresh during another run follows that run", async () => {
  await refreshWith({ status: 409, body: { error: {}, active_run_id: "r2" } }, ["running", "running", "succeeded"]);
  expect(await screen.findByText("A refresh was already running. Waiting for it…")).toBeTruthy();
  expect(await screen.findByText("Refresh finished: 4 new articles, 3 already known.", {}, { timeout: 5000 })).toBeTruthy();
});

test("a failed run and a refused refresh are both reported", async () => {
  await refreshWith({ status: 202, body: { run_id: "r2" } }, ["failed"]);
  expect(await screen.findByText(/The refresh failed/)).toBeTruthy();
  answers["/ingestion/refresh"] = () => ({ status: 500 });
  await userEvent.setup({ advanceTimers: vi.advanceTimersByTime }).click(screen.getByRole("button", { name: "Refresh now" }));
  expect(await screen.findByText(/could not be started/)).toBeTruthy();
});

test("signing out returns to the sign-in page, even if the session had already ended", async () => {
  for (const status of [204, 401]) {
    replace.mockReset();
    answers["/logout"] = () => ({ status });
    render(<SignOutButton />);
    await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/admin/login"));
    cleanup();
  }
});

test("a sign-out that fails says so", async () => {
  answers["/logout"] = () => ({ status: 503 });
  render(<SignOutButton />);
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Sign out failed");
  expect(replace).not.toHaveBeenCalled();
});
