import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./src/i18n/request.ts");
const backend = new URL(process.env.BACKEND_URL ?? "http://localhost:8000");

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(self), geolocation=()" },
];

const config: NextConfig = {
  output: "standalone",
  // Caddy compresses every response (deploy/Caddyfile, `encode`). Compressing here as well ran gzip
  // in the single Node process: 7.8 of the 10.2 ms of CPU a cached page cost (docs/OPERATIONS.md, Capacity).
  compress: false,
  poweredByHeader: false,
  reactStrictMode: true,
  // Volunteer applications carry a résumé of up to 5 MB through a server action.
  experimental: { serverActions: { bodySizeLimit: "6mb" } },
  images: {
    qualities: [75, 80],
    remotePatterns: [
      { protocol: backend.protocol.replace(":", "") as "http" | "https", hostname: backend.hostname, port: backend.port },
    ],
  },
  // The mentor list moved into the combined mentorship directory; query strings carry over.
  async redirects() {
    return [
      { source: "/:locale(zh|en)/mentorship/mentors", destination: "/:locale/mentorship/people?role=mentor", permanent: true },
    ];
  },
  // Uploaded media and Wagtail renditions are served by Django; proxy them same-origin.
  async rewrites() {
    return [{ source: "/media/:path*", destination: `${backend.origin}/media/:path*` }];
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default withNextIntl(config);
