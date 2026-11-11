import "server-only";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

export interface StoryListItem {
  id: number;
  meta: { slug: string };
  title: string;
  published_on: string;
  excerpt: string;
  cover_thumb: { url: string } | null;
}

export interface StoryDetail extends StoryListItem {
  author_name: string;
  cover: { url: string } | null;
  body: { type: string; value: unknown; id: string }[];
}

const wagtailLocale = (locale: string) => (locale === "zh" ? "zh-hans" : "en");

async function cms<T>(path: string, revalidate = 300): Promise<T | null> {
  try {
    const res = await fetch(`${BACKEND_URL}/cms/api/v2${path}`, { next: { revalidate } });
    return res.ok ? ((await res.json()) as T) : null;
  } catch {
    return null;
  }
}

/** Wagtail returns renditions as absolute backend URLs; serve media through our /media rewrite instead. */
export function mediaUrl(url: string | undefined | null): string | null {
  if (!url) return null;
  try {
    const u = new URL(url, BACKEND_URL);
    return u.pathname.startsWith("/media/") ? u.pathname : url;
  } catch {
    return url;
  }
}

export async function listStories(locale: string, limit = 24) {
  return (await listStoriesState(locale, limit)).items;
}

export async function listStoriesState(locale: string, limit = 24) {
  const q = new URLSearchParams({
    type: "cms.StoryPage",
    fields: "published_on,excerpt,cover_thumb",
    locale: wagtailLocale(locale),
    order: "-published_on",
    limit: String(limit),
  });
  const data = await cms<{ items: StoryListItem[] }>(`/pages/?${q}`);
  return { items: data?.items ?? [], unavailable: data === null };
}

export async function getStory(locale: string, slug: string) {
  const q = new URLSearchParams({ type: "cms.StoryPage", fields: "*", slug, locale: wagtailLocale(locale) });
  return (await cms<{ items: StoryDetail[] }>(`/pages/?${q}`))?.items[0] ?? null;
}
