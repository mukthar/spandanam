import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "SPANDANAM | സ്പന്ദനം",
  description: "Malayalam-first news from trusted publishers, newest first.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ml" className="h-full antialiased">
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
