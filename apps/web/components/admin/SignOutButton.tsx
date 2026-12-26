"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { signOut } from "@/lib/admin-api";

export function SignOutButton() {
  const router = useRouter();
  const [status, setStatus] = useState<"idle" | "busy" | "failed">("idle");

  async function leave() {
    setStatus("busy");
    try {
      await signOut();
      router.replace("/admin/login");
    } catch {
      setStatus("failed"); // still signed in, so don't pretend otherwise
    }
  }

  return (
    <>
      {status === "failed" && <span role="alert" className="text-destructive">Sign out failed. Try again.</span>}
      <Button variant="outline" size="sm" onClick={leave} disabled={status === "busy"}>
        Sign out
      </Button>
    </>
  );
}
