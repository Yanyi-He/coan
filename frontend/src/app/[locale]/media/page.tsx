import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { MediaFeed } from "@/components/media/MediaFeed";
import type { FeedMode, FeedPage } from "@/lib/media";
import { shortloopGet } from "@/server/media";
import { getSession } from "@/server/session";

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("media");
  return { title: t("title"), description: t("metaDescription") };
}

const MODES: FeedMode[] = ["recommend", "following", "latest"];

/**
 * Community videos: an immersive, full-height vertical feed (no PageHead — the player is the
 * page). Content and recommendations come from Shortloop through /api/media.
 */
export default async function MediaPage({ params, searchParams }: {
  params: Promise<{ locale: string }>; searchParams: Promise<{ mode?: string; category?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const [query, session] = await Promise.all([searchParams, getSession()]);
  const mode = MODES.includes(query.mode as FeedMode) ? (query.mode as FeedMode) : "recommend";
  const category = ["community", "life", "language", "careers"].includes(query.category ?? "") ? query.category! : "";
  // Server-render the first page so the first clip starts without a client round trip.
  const q = new URLSearchParams({ mode, limit: "8", ...(category ? { category } : {}) });
  const first = await shortloopGet<FeedPage>(`/feed?${q}`);
  return <MediaFeed signedIn={Boolean(session)} viewerId={session?.user.id} mode={mode} category={category}
    canReview={Boolean(session?.user.is_moderator)} initial={mode === "following" && !session ? null : first} />;
}
