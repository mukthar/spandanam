import Link from "next/link";

export function SiteHeader() {
  return (
    <header className="border-b">
      <div className="mx-auto w-full max-w-3xl px-4 py-3">
        <Link
          href="/"
          className="inline-flex items-center gap-2.5 rounded-sm outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
        >
          {/* Placeholder mark: a pulse, which is what "spandanam" means. The final logo is undecided. */}
          <svg viewBox="0 0 32 32" aria-hidden="true" className="size-8 text-primary">
            <rect width="32" height="32" rx="7" fill="currentColor" />
            <path
              d="M5 17h5l3-8 5 15 3-7h6"
              fill="none"
              stroke="var(--primary-foreground)"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          <span className="text-xl font-bold tracking-wide">SPANDANAM</span>
          <span className="text-lg text-muted-foreground">സ്പന്ദനം</span>
        </Link>
      </div>
    </header>
  );
}
