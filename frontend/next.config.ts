import type { NextConfig } from "next";

// The browser always calls same-origin /api/v1/*; Next proxies to the FastAPI service.
// API_URL is read at build time (Docker passes http://api:8000).
const API_URL = process.env.API_URL ?? "http://localhost:8000";

const config: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${API_URL}/api/v1/:path*` }];
  },
};

export default config;
