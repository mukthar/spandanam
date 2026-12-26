import { Suspense } from "react";
import { redirect } from "next/navigation";
import { connection } from "next/server";

import { AdminDashboard } from "@/components/admin/AdminDashboard";
import { SignOutButton } from "@/components/admin/SignOutButton";
import { Brand } from "@/components/SiteHeader";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { getAdmin } from "@/lib/admin-session";

/** Shows nothing without a session. The API checks it again for every piece of data. */
async function SignedInDashboard() {
  await connection(); // never part of the build, and outside the try, which must not catch it
  let admin;
  try {
    admin = await getAdmin();
  } catch (error) {
    console.error("Could not check the admin session:", error);
    return (
      <Alert variant="destructive">
        <AlertTitle>The admin area is unavailable</AlertTitle>
        <AlertDescription>The API can&apos;t be reached. Check that it is running, then reload this page.</AlertDescription>
      </Alert>
    );
  }
  if (!admin) redirect("/admin/login");
  return (
    <>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">Dashboard</h1>
        <div className="flex min-w-0 flex-wrap items-center gap-3 text-sm text-muted-foreground">
          <span className="wrap-anywhere">{admin.email}</span>
          <SignOutButton />
        </div>
      </div>
      <AdminDashboard />
    </>
  );
}

export default function AdminPage() {
  return (
    <>
      <header className="border-b">
        <div className="mx-auto w-full max-w-6xl px-4 py-3">
          <Brand />
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
        <Suspense fallback={<Skeleton className="h-9 w-48" />}>
          <SignedInDashboard />
        </Suspense>
      </main>
    </>
  );
}
