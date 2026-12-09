import type { MetadataRoute } from "next";
import { GUIDES } from "@/content/resources";
import { STATIC_STORIES } from "@/content/stories";
import { TREE_EVENT_SLUG } from "@/content/community-events";

// SITE_URL is runtime configuration: the same image runs the rehearsal and production, so this route
// is rendered per request instead of at build time (where it baked in the build machine's URL).
export const dynamic = "force-dynamic";

const PATHS = ["", "/forum", "/events", "/employment", "/assistant", "/assistant/settlement", "/assistant/career", "/assistant/language", "/assistant/how-it-works", "/employment/jobs", "/mentorship", "/mentorship/people", "/shop", "/stories", "/about", "/volunteer", "/credits", "/language", "/language/weekly", "/donate", "/contact", `/events/${TREE_EVENT_SLUG}`, ...GUIDES.map((g) => `/stories/${g.slug}`), ...STATIC_STORIES.map((s) => `/stories/${s.slug}`)];

export default function sitemap(): MetadataRoute.Sitemap {
  const base = process.env.SITE_URL ?? "http://localhost:3000";
  return PATHS.map((p) => ({
    url: `${base}/zh${p}`,
    changeFrequency: "daily",
    alternates: { languages: { "zh-CN": `${base}/zh${p}`, en: `${base}/en${p}` } },
  }));
}
