// Next.js puts NEXT_PUBLIC_ values into the browser bundle, and the rewrite in next.config.ts, at build time.
export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
