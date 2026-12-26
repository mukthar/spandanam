"use client";

import { useRef, useState } from "react";
import type { ArticlePage } from "@spandanam/shared-types/articles";

import { ArticleItem } from "@/components/ArticleItem";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { fetchArticles } from "@/lib/api";
import { loadNextPage, startFeed } from "@/lib/feed";

/** The unified feed: the server's first page, then more pages on request. */
export function ArticleFeed({ firstPage }: { firstPage: ArticlePage }) {
  const [feed, setFeed] = useState(() => startFeed(firstPage));
  const [status, setStatus] = useState<"idle" | "loading" | "failed">("idle");
  const busy = useRef(false); // set at once, so a double click can't load a page twice

  async function loadMore() {
    if (busy.current) return;
    busy.current = true;
    setStatus("loading");
    try {
      setFeed(await loadNextPage(feed, fetchArticles));
      setStatus("idle");
    } catch {
      setStatus("failed");
    } finally {
      busy.current = false;
    }
  }

  if (feed.articles.length === 0) {
    return (
      <Alert role="status">
        <AlertTitle className="line-clamp-none">ഇപ്പോൾ വാർത്തകളൊന്നുമില്ല</AlertTitle>
        <AlertDescription>പുതിയ വാർത്തകൾ എത്തുമ്പോൾ ഇവിടെ കാണാം.</AlertDescription>
      </Alert>
    );
  }

  return (
    <>
      <ol className="divide-y border-y">
        {feed.articles.map((article) => (
          <li key={article.id}>
            <ArticleItem article={article} />
          </li>
        ))}
      </ol>
      <div className="flex flex-col items-center gap-3 py-6">
        {status === "failed" && (
          <Alert variant="destructive">
            <AlertTitle className="line-clamp-none">കൂടുതൽ വാർത്തകൾ ലോഡ് ചെയ്യാനായില്ല. വീണ്ടും ശ്രമിക്കുക.</AlertTitle>
          </Alert>
        )}
        {feed.hasMore ? (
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
          {feed.articles.length} വാർത്തകൾ കാണിക്കുന്നു
        </p>
      </div>
    </>
  );
}
