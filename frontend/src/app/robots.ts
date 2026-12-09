import type { MetadataRoute } from "next";

// SITE_URL is runtime configuration: the same image runs the rehearsal and production, so this route
// is rendered per request instead of at build time (where it baked in the build machine's URL).
export const dynamic = "force-dynamic";

export default function robots(): MetadataRoute.Robots {
  const base = process.env.SITE_URL ?? "http://localhost:3000";
  return {
    rules: { userAgent: "*", allow: "/", disallow: ["/api/", "/*/account", "/*/messages", "/*/notifications"] },
    sitemap: `${base}/sitemap.xml`,
  };
}
