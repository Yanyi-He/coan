import type { MetadataRoute } from "next";
import { GUIDES } from "@/content/resources";
import { STATIC_STORIES } from "@/content/stories";
import { TREE_EVENT_SLUG } from "@/content/community-events";
import { backend } from "@/server/backend";

// SITE_URL is runtime configuration: the same image runs the rehearsal and production, so this route
// is rendered per request instead of at build time (where it baked in the build machine's URL).
export const dynamic = "force-dynamic";

const PATHS = ["", "/forum", "/events", "/employment", "/assistant", "/assistant/settlement", "/assistant/career", "/assistant/language", "/assistant/how-it-works", "/employment/jobs", "/mentorship", "/mentorship/people", "/shop", "/stories", "/about", "/privacy", "/terms", "/accessibility", "/volunteer", "/credits", "/language", "/language/weekly", "/language/words", "/donate", "/contact", `/events/${TREE_EVENT_SLUG}`, ...GUIDES.map((g) => `/stories/${g.slug}`), ...STATIC_STORIES.map((s) => `/stories/${s.slug}`)];

type Entry = { path: string; langs: string[]; updated_at: string };

/** Every page in both languages, each entry listing its translation; English first. Member posts and
 * events are listed only under the languages they can be read in (from the backend's sitemap feed). */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const base = process.env.SITE_URL ?? "http://localhost:3000";
  const both = (p: string) => ({ en: `${base}/en${p}`, "zh-CN": `${base}/zh${p}`, "x-default": `${base}/en${p}` });
  const fixed = PATHS.flatMap((p) =>
    (["en", "zh"] as const).map((locale) => ({
      url: `${base}/${locale}${p}`,
      changeFrequency: "daily" as const,
      alternates: { languages: both(p) },
    })),
  );
  const feed = await backend<{ posts: Entry[]; events: Entry[] }>("/sitemap", { auth: false, revalidate: 1800 }).catch(
    () => ({ posts: [], events: [] }),
  );
  const listed = new Set(PATHS);
  const dynamicPages = [...feed.events, ...feed.posts].filter((e) => !listed.has(e.path)).flatMap((e) => {
    const langs = (["en", "zh"] as const).filter((l) => e.langs.includes(l));
    return langs.map((locale) => ({
      url: `${base}/${locale}${e.path}`,
      lastModified: e.updated_at,
      ...(langs.length === 2 ? { alternates: { languages: both(e.path) } } : {}),
    }));
  });
  return [...fixed, ...dynamicPages];
}
