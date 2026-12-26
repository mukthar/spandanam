import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Admin | SPANDANAM",
  description: "SPANDANAM administration.",
  robots: { index: false, follow: false },
};

/** The admin area is in English, unlike the reader's side of the site. */
export default function AdminLayout({ children }: LayoutProps<"/admin">) {
  return (
    <div lang="en" className="flex flex-1 flex-col">
      {children}
    </div>
  );
}
