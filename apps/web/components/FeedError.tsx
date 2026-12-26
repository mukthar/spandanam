"use client";

import { useTransition } from "react";
import { useRouter } from "next/navigation";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

/** Shown when the first page can't be loaded. Says nothing about the cause; the server logs it. */
export function FeedError() {
  const router = useRouter();
  const [retrying, startTransition] = useTransition();

  return (
    <Alert>
      <AlertTitle className="line-clamp-none">വാർത്തകൾ ലോഡ് ചെയ്യാനായില്ല</AlertTitle>
      <AlertDescription>
        <p>അൽപ്പസമയത്തിനു ശേഷം വീണ്ടും ശ്രമിക്കുക.</p>
        <Button
          variant="outline"
          size="sm"
          className="mt-2 aria-disabled:pointer-events-none aria-disabled:opacity-50"
          aria-disabled={retrying}
          onClick={() => startTransition(() => router.refresh())}
        >
          {retrying ? "ശ്രമിക്കുന്നു…" : "വീണ്ടും ശ്രമിക്കുക"}
        </Button>
      </AlertDescription>
    </Alert>
  );
}
