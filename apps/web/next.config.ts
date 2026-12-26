import type { NextConfig } from "next";

import { API_BASE_URL } from "./lib/api-base";

const nextConfig: NextConfig = {
  /* config options here */
  cacheComponents: true,
  partialPrefetching: true,
  // The browser reaches the admin API through this site, so the session cookie belongs to this
  // site only and never has to be sent across sites.
  async rewrites() {
    return [{ source: "/api/v1/admin/:path*", destination: `${API_BASE_URL}/api/v1/admin/:path*` }];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
