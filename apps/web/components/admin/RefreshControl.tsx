"use client";

import { useEffect, useRef, useState } from "react";
import type { IngestionRun } from "@spandanam/shared-types/admin";

import { Button } from "@/components/ui/button";
import { AdminApiError, getRecentRuns, startRefresh } from "@/lib/admin-api";

const POLL_MS = 2_000;
const MAX_POLLS = 150; // five minutes, then stop watching; the run itself carries on

const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

function describe(run: IngestionRun): string {
  const counts = `${count(run.articles_inserted, "new article")}, ${run.duplicates_skipped} already known`;
  switch (run.status) {
    case "succeeded":
      return `Refresh finished: ${counts}.`;
    case "partial":
      return `Refresh finished: ${counts}. ${count(run.error_count, "source")} failed.`;
    case "aborted":
      return "The refresh was stopped before it finished.";
    default:
      return "The refresh failed. See the recent errors below.";
  }
}

/** Starts a run and follows it to its end. */
export function RefreshControl({ onChange, onSignedOut }: { onChange: () => void; onSignedOut: () => void }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; failed?: boolean } | null>(null);
  const working = useRef(false); // set at once, so a double click starts one refresh
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  async function follow(runId: string): Promise<IngestionRun | null> {
    for (let poll = 0; poll < MAX_POLLS && mounted.current; poll++) {
      try {
        const run = (await getRecentRuns()).find((candidate) => candidate.id === runId);
        if (run && run.status !== "running") return run;
      } catch (error) {
        if (error instanceof AdminApiError && error.status === 401) throw error;
        // Anything else may pass, and the run doesn't depend on this page. Keep watching.
      }
      await new Promise((resolve) => setTimeout(resolve, POLL_MS));
    }
    return null;
  }

  async function refresh() {
    if (working.current) return;
    working.current = true;
    setBusy(true);
    setMessage({ text: "Starting…" });
    try {
      const { runId, alreadyRunning } = await startRefresh();
      setMessage({ text: alreadyRunning ? "A refresh was already running. Waiting for it…" : "Refresh started. Checking the sources…" });
      onChange();
      const run = runId && (await follow(runId));
      setMessage(run
        ? { text: describe(run), failed: run.status === "failed" || run.status === "aborted" }
        : { text: "A refresh is still running. Reload this page later to see how it went." });
      onChange();
    } catch (error) {
      if (error instanceof AdminApiError && error.status === 401) return onSignedOut();
      setMessage({ text: "The refresh could not be started. Try again in a moment.", failed: true });
    } finally {
      working.current = false;
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      {/* aria-disabled, not disabled, so keyboard focus stays here while the refresh runs. */}
      <Button onClick={refresh} aria-disabled={busy} className="aria-disabled:pointer-events-none aria-disabled:opacity-50">
        {busy ? "Refreshing…" : "Refresh now"}
      </Button>
      <p role="status" className={message?.failed ? "text-sm text-destructive" : "text-sm text-muted-foreground"}>
        {message?.text}
      </p>
    </div>
  );
}
