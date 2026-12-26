import { Skeleton } from "@/components/ui/skeleton";

/** Shown while the first page of the feed loads. */
export function FeedSkeleton() {
  return (
    <div role="status">
      <span className="sr-only">വാർത്തകൾ ലോഡ് ചെയ്യുന്നു…</span>
      <div aria-hidden="true" className="divide-y border-y">
        {Array.from({ length: 8 }, (_, index) => (
          <div key={index} className="space-y-3 py-5">
            <Skeleton className="h-5 w-11/12" />
            <Skeleton className="h-4 w-2/5" />
          </div>
        ))}
      </div>
    </div>
  );
}
