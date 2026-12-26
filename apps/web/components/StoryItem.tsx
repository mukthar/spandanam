"use client";

import { useCallback, useState } from "react";
import type { Article, Story } from "@spandanam/shared-types/articles";

import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { formatPublishedAt } from "@/lib/format";

/** Ingestion only stores http(s) links; this keeps any other kind from ever being used. */
const isWebLink = (url: string) => /^https?:\/\//i.test(url);

/** The publisher's own words, shown exactly as they came. */
function Headline({ article }: { article: Article }) {
  if (!isWebLink(article.original_url)) return article.title;
  return (
    <a
      href={article.original_url}
      target="_blank"
      rel="noopener noreferrer"
      className="rounded-sm underline-offset-4 outline-none visited:text-muted-foreground hover:text-primary hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50"
    >
      {article.title}
      <span lang="ml" className="sr-only"> (പുതിയ ടാബിൽ തുറക്കും)</span>
    </a>
  );
}

function Byline({ article }: { article: Article }) {
  return (
    <>
      <span className="font-medium text-foreground">{article.source.name}</span>
      {article.published_at ? (
        // The server and the browser may punctuate the same date slightly differently.
        <time dateTime={article.published_at} suppressHydrationWarning>
          {formatPublishedAt(article.published_at)}
        </time>
      ) : (
        <span>തീയതി ലഭ്യമല്ല</span>
      )}
    </>
  );
}

const DETAILS = "mt-1 flex flex-wrap items-center gap-x-3 text-sm leading-relaxed text-muted-foreground";

function Description({ article }: { article: Article }) {
  const [open, setOpen] = useState(false);
  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <div className={DETAILS}>
        <Byline article={article} />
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
          <p lang={article.language ?? undefined} className="mt-1 leading-relaxed wrap-anywhere">
            {article.description}
          </p>
        </CollapsibleContent>
      )}
    </Collapsible>
  );
}

function OtherArticles({ articles, sourceCount }: { articles: Article[]; sourceCount: number }) {
  return (
    <Collapsible className="group mt-1">
      <CollapsibleTrigger asChild>
        <Button variant="secondary" size="sm">
          {sourceCount} മാധ്യമങ്ങളിൽ
          <span aria-hidden="true" className="group-data-[state=open]:rotate-180">
            ▾
          </span>
        </Button>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <ul className="mt-3 space-y-3 border-l-2 pl-4">
          {articles.map((article) => (
            <li key={article.id}>
              <p lang={article.language ?? undefined} className="leading-relaxed wrap-anywhere">
                <Headline article={article} />
              </p>
              <div className={DETAILS}>
                <Byline article={article} />
              </div>
            </li>
          ))}
        </ul>
      </CollapsibleContent>
    </Collapsible>
  );
}

/**
 * The first picture that loads. The browser gets it from the publisher; this site keeps no copy.
 *
 * A publisher may refuse to show its pictures here. The next one is tried, and then none is shown.
 */
function Picture({ urls }: { urls: string[] }) {
  const [failed, setFailed] = useState(0);
  // A picture in the server's page can fail before React is listening for it.
  const check = useCallback((image: HTMLImageElement | null) => {
    if (image?.complete && image.naturalWidth === 0) setFailed((count) => count + 1);
  }, []);
  if (failed >= urls.length) return null;
  return (
    // next/image would fetch the picture and store a copy on this site's server.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      key={failed}
      ref={check}
      src={urls[failed]}
      alt="" // the headline beside it says what the story is
      loading="lazy"
      decoding="async"
      onError={() => setFailed(failed + 1)}
      className="aspect-4/3 w-24 shrink-0 self-start rounded-md bg-muted object-cover sm:w-36"
    />
  );
}

/** One story: its newest article, and on request the others about it. */
export function StoryItem({ story }: { story: Story }) {
  const [article, ...others] = story.articles;
  const pictures = story.articles.flatMap(({ image_url }) => (image_url && isWebLink(image_url) ? [image_url] : []));
  return (
    <article className="py-4">
      <div className="flex gap-4">
        <div className="min-w-0 flex-1">
          <h3 lang={article.language ?? undefined} className="text-lg leading-relaxed font-semibold wrap-anywhere">
            <Headline article={article} />
          </h3>
          <Description article={article} />
        </div>
        <Picture urls={pictures} />
      </div>
      {others.length > 0 && <OtherArticles articles={others} sourceCount={story.source_count} />}
    </article>
  );
}
