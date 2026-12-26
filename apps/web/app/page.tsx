import { Suspense } from "react";
import { connection } from "next/server";

import { ArticleFeed } from "@/components/ArticleFeed";
import { FeedError } from "@/components/FeedError";
import { FeedSkeleton } from "@/components/FeedSkeleton";
import { SiteHeader } from "@/components/SiteHeader";
import { fetchArticles } from "@/lib/api";

async function LatestArticles() {
  await connection(); // never part of the build: the feed is read when a reader asks for it
  let firstPage;
  try {
    firstPage = await fetchArticles(0);
  } catch (error) {
    console.error("Could not load the feed:", error);
    return <FeedError />;
  }
  return <ArticleFeed firstPage={firstPage} />;
}

export default function Home() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-6">
        <h1 className="mb-4 text-2xl leading-relaxed font-bold">ഏറ്റവും പുതിയ വാർത്തകൾ</h1>
        <Suspense fallback={<FeedSkeleton />}>
          <LatestArticles />
        </Suspense>
      </main>
    </>
  );
}
