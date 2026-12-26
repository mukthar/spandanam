"use client";

import { useState } from "react";
import type { Article } from "@spandanam/shared-types/articles";

import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { formatPublishedAt } from "@/lib/format";

/** One headline in the feed. The publisher's own words are shown exactly as they came. */
export function ArticleItem({ article }: { article: Article }) {
  const [open, setOpen] = useState(false);
  const language = article.language ?? undefined;
  // Ingestion only stores http(s) links; this keeps any other kind from ever being clickable.
  const linked = /^https?:\/\//i.test(article.original_url);

  return (
    <article className="py-4">
      <h2 lang={language} className="text-lg leading-relaxed font-semibold wrap-anywhere">
        {linked ? (
          <a
            href={article.original_url}
            target="_blank"
            rel="noopener noreferrer"
            className="rounded-sm underline-offset-4 outline-none visited:text-muted-foreground hover:text-primary hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50"
          >
            {article.title}
            <span lang="ml" className="sr-only"> (പുതിയ ടാബിൽ തുറക്കും)</span>
          </a>
        ) : (
          article.title
        )}
      </h2>
      <Collapsible open={open} onOpenChange={setOpen}>
        <div className="mt-1 flex flex-wrap items-center gap-x-3 text-sm leading-relaxed text-muted-foreground">
          <span className="font-medium text-foreground">{article.source.name}</span>
          {article.published_at ? (
            // The server and the browser may punctuate the same date slightly differently.
            <time dateTime={article.published_at} suppressHydrationWarning>
              {formatPublishedAt(article.published_at)}
            </time>
          ) : (
            <span>തീയതി ലഭ്യമല്ല</span>
          )}
          {article.description && (
            <CollapsibleTrigger asChild>
              <Button variant="link" size="sm" className="px-0">
                {open ? "വിവരണം മറയ്ക്കുക" : "വിവരണം കാണുക"}
              </Button>
            </CollapsibleTrigger>
          )}
        </div>
        {article.description && (
          <CollapsibleContent>
            <p lang={language} className="mt-1 leading-relaxed wrap-anywhere">
              {article.description}
            </p>
          </CollapsibleContent>
        )}
      </Collapsible>
    </article>
  );
}
