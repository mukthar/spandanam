"use client";

import { useRef, useState } from "react";
import type { Story, StoryPage } from "@spandanam/shared-types/articles";

import { StoryItem } from "@/components/StoryItem";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { fetchStories } from "@/lib/api";
import { loadNextPage, startFeed } from "@/lib/feed";

const SECTION_HEADING = "text-lg leading-relaxed font-bold text-primary";

function StoryList({ stories }: { stories: Story[] }) {
  return (
    <ol className="divide-y border-y">
      {stories.map((story) => (
        <li key={story.id}>
          <StoryItem story={story} />
        </li>
      ))}
    </ol>
  );
}

/** Top stories, then every other story: the server's first page, and more pages on request. */
export function StoryFeed({ top, firstPage }: { top: Story[]; firstPage: StoryPage }) {
  const [feed, setFeed] = useState(() => startFeed(top, firstPage));
  const [status, setStatus] = useState<"idle" | "loading" | "failed">("idle");
  const busy = useRef(false); // set at once, so a double click can't load a page twice

  async function loadMore() {
    if (busy.current) return;
    busy.current = true;
    setStatus("loading");
    try {
      setFeed(await loadNextPage(feed, fetchStories));
      setStatus("idle");
    } catch {
      setStatus("failed");
    } finally {
      busy.current = false;
    }
  }

  if (feed.top.length + feed.stories.length === 0) {
    return (
      <Alert role="status">
        <AlertTitle className="line-clamp-none">ഇപ്പോൾ വാർത്തകളൊന്നുമില്ല</AlertTitle>
        <AlertDescription>പുതിയ വാർത്തകൾ എത്തുമ്പോൾ ഇവിടെ കാണാം.</AlertDescription>
      </Alert>
    );
  }

  return (
    <>
      {feed.top.length > 0 && (
        <section aria-labelledby="top-stories" className="mb-8">
          <h2 id="top-stories" className={`mb-2 ${SECTION_HEADING}`}>
            പ്രധാന വാർത്തകൾ
          </h2>
          <StoryList stories={feed.top} />
        </section>
      )}
      {feed.stories.length > 0 && (
        <section aria-labelledby="other-stories">
          {/* Only needed on screen when something else comes first. */}
          <h2 id="other-stories" className={feed.top.length > 0 ? `mb-2 ${SECTION_HEADING}` : "sr-only"}>
            മറ്റു വാർത്തകൾ
          </h2>
          <StoryList stories={feed.stories} />
        </section>
      )}
      <div className="flex flex-col items-center gap-3 py-6">
        {status === "failed" && (
          <Alert variant="destructive">
            <AlertTitle className="line-clamp-none">കൂടുതൽ വാർത്തകൾ ലോഡ് ചെയ്യാനായില്ല. വീണ്ടും ശ്രമിക്കുക.</AlertTitle>
          </Alert>
        )}
        {feed.nextCursor !== null ? (
          // aria-disabled, not disabled, so keyboard focus stays here while a page loads.
          <Button
            variant="outline"
            onClick={loadMore}
            aria-disabled={status === "loading"}
            className="aria-disabled:pointer-events-none aria-disabled:opacity-50"
          >
            {status === "loading" ? "ലോഡ് ചെയ്യുന്നു…" : "കൂടുതൽ വാർത്തകൾ"}
          </Button>
        ) : (
          <p className="text-sm text-muted-foreground">എല്ലാ വാർത്തകളും കണ്ടുകഴിഞ്ഞു</p>
        )}
        <p role="status" className="sr-only">
          {feed.top.length + feed.stories.length} വാർത്തകൾ കാണിക്കുന്നു
        </p>
      </div>
    </>
  );
}
