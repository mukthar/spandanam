import { SiteHeader } from "@/components/SiteHeader";

// M1 shell only. The article feed arrives in milestone M3 (SP-021 to SP-029).
export default function Home() {
  return (
    <>
      <SiteHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-8">
        <h1 lang="ml" className="text-2xl font-semibold leading-relaxed">
          ഏറ്റവും പുതിയ വാർത്തകൾ
        </h1>
        <p className="mt-2 text-zinc-600 dark:text-zinc-400">
          Latest news from Malayalam publishers will appear here.
        </p>
      </main>
    </>
  );
}
