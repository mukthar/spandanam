import { Suspense } from "react";
import { connection } from "next/server";

import { FeedError } from "@/components/FeedError";
import { FeedSkeleton } from "@/components/FeedSkeleton";
import { SiteHeader } from "@/components/SiteHeader";
import { StoryFeed } from "@/components/StoryFeed";
import { fetchStories, fetchTopStories } from "@/lib/api";

async function LatestStories() {
  await connection(); // never part of the build: the feed is read when a reader asks for it
  const [top, firstPage] = await Promise.allSettled([fetchTopStories(), fetchStories(null)]);
  if (firstPage.status === "rejected") {
    console.error("Could not load the feed:", firstPage.reason);
    return <FeedError />;
  }
  if (top.status === "rejected") console.error("Could not load the top stories:", top.reason);
  // Without the top stories the feed is still complete: they are in it, in their usual place.
  return <StoryFeed top={top.status === "fulfilled" ? top.value : []} firstPage={firstPage.value} />;
}

export default function Home() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-6">
        <h1 className="mb-4 text-2xl leading-relaxed font-bold">ഏറ്റവും പുതിയ വാർത്തകൾ</h1>
        <Suspense fallback={<FeedSkeleton />}>
          <LatestStories />
        </Suspense>
      </main>
    </>
  );
}
