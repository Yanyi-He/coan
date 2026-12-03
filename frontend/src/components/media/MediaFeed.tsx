"use client";

import { useInfiniteQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { Link } from "@/i18n/navigation";
import { type FeedMode, type FeedPage, fromFeed, MAX_FEED_ITEMS, MEDIA_CATEGORIES, mediaApi } from "@/lib/media";

import { MediaCard } from "./MediaCard";

const MODES: FeedMode[] = ["recommend", "following", "latest"];

export function MediaFeed({ signedIn, viewerId, mode, category, canReview, initial }: {
  signedIn: boolean; viewerId?: number; mode: FeedMode; category: string; canReview: boolean; initial: FeedPage | null;
}) {
  const t = useTranslations("media");
  const scroller = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState<string | null>(null);
  const [muted, setMuted] = useState(true);
  const feed = useInfiniteQuery({
    queryKey: ["media-feed", mode, category, viewerId ?? 0],
    initialPageParam: "",
    queryFn: ({ pageParam }) => {
      const q = new URLSearchParams({ mode, limit: "8" });
      if (category) q.set("category", category);
      if (pageParam && mode !== "recommend") q.set("cursor", pageParam);
      return mediaApi<FeedPage>(`/feed?${q}`);
    },
    getNextPageParam: (page) => (page.next_cursor && page.items.length ? page.next_cursor : undefined),
    enabled: mode !== "following" || signedIn,
    initialData: initial ? { pages: [initial], pageParams: [""] } : undefined,
    retry: 1, staleTime: Infinity, gcTime: 5 * 60_000,
  });
  const videos = [...new Map((feed.data?.pages.flatMap(fromFeed) ?? []).map((v) => [v.id, v])).values()].slice(0, MAX_FEED_ITEMS);
  const activeIndex = videos.findIndex((v) => v.id === active);

  const onVisible = useCallback((id: string, visible: boolean) => {
    setActive((prev) => (visible ? id : prev === id ? null : prev));
  }, []);

  // Fetch the next page while two clips remain, so the swipe never waits on the network.
  useEffect(() => {
    if (activeIndex >= 0 && activeIndex >= videos.length - 3 && feed.hasNextPage && !feed.isFetchingNextPage && videos.length < MAX_FEED_ITEMS) {
      void feed.fetchNextPage();
    }
  }, [activeIndex, videos.length, feed]);

  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (target.closest("input, textarea, select, [contenteditable]")) return;
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp" && e.key !== "j" && e.key !== "k") return;
      e.preventDefault();
      const down = e.key === "ArrowDown" || e.key === "j";
      const slides = el.querySelectorAll<HTMLElement>(".sv-slide");
      const next = slides[Math.max(0, Math.min(slides.length - 1, activeIndex + (down ? 1 : -1)))];
      next?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [activeIndex]);

  const href = (m: FeedMode, c: string) => `/media?${new URLSearchParams({ mode: m, ...(c ? { category: c } : {}) })}`;
  let body: React.ReactNode;
  if (mode === "following" && !signedIn) {
    body = <div className="sv-empty"><h2>{t("followingSignIn")}</h2><Link className="c-btn c-btn--primary" href="/login?next=/media?mode=following">{t("signIn")}</Link></div>;
  } else if (feed.isPending) {
    body = <div className="sv-empty" role="status" aria-busy="true"><span className="sv-spinner" /><span className="u-visually-hidden">{t("loading")}</span></div>;
  } else if (feed.isError && !videos.length) {
    body = <div className="sv-empty" role="alert"><h2>{t("feedError")}</h2><button className="c-btn c-btn--secondary" disabled={feed.isFetching} onClick={() => void feed.refetch()}>{t("retry")}</button></div>;
  } else if (!videos.length) {
    body = (
      <div className="sv-empty">
        <h2>{mode === "following" ? t("emptyFollowing") : category ? t("emptyCategory") : t("emptyTitle")}</h2>
        <Link className="c-btn c-btn--primary" href={mode === "following" || category ? "/media" : "/media/studio"}>
          {mode === "following" || category ? t("browseAll") : t("shareVideo")}
        </Link>
      </div>
    );
  } else {
    body = videos.map((video, i) => (
      <MediaCard key={video.id} video={video} signedIn={signedIn} viewerId={viewerId} active={active === video.id}
        preload={activeIndex >= 0 && i === activeIndex + 1} muted={muted} onMutedChange={setMuted} onVisible={onVisible} />
    ));
  }

  return (
    <div className="sv-app" data-tone="dark">
      <header className="sv-top">
        <nav className="sv-tabs" aria-label={t("feedTabs")}>
          {MODES.map((m) => <Link key={m} href={href(m, category)} aria-current={mode === m ? "page" : undefined} scroll={false}>{t(`modes.${m}`)}</Link>)}
        </nav>
        <div className="sv-top__tools">
          {canReview ? <Link className="sv-chip" href="/media/review">{t("reviewQueue")}</Link> : null}
          <Link className="sv-chip sv-chip--primary" href={signedIn ? "/media/studio" : "/login?next=/media/studio"}>{t("upload")}</Link>
        </div>
        <nav className="sv-topics" aria-label={t("topics")}>
          <Link href={href(mode, "")} aria-current={!category ? "page" : undefined} scroll={false}>{t("allTopics")}</Link>
          {MEDIA_CATEGORIES.map((c) => <Link key={c} href={href(mode, c)} aria-current={category === c ? "page" : undefined} scroll={false}>{t(`categories.${c}`)}</Link>)}
        </nav>
      </header>
      <div className="sv-scroller" ref={scroller}>
        {body}
        {feed.isFetchNextPageError ? (
          <div className="sv-end" role="alert"><p>{t("moreError")}</p><button className="c-btn c-btn--secondary c-btn--sm" onClick={() => void feed.fetchNextPage()}>{t("retry")}</button></div>
        ) : videos.length && !feed.hasNextPage ? <div className="sv-end"><p>{t("caughtUp")}</p><button className="c-btn c-btn--secondary c-btn--sm" onClick={() => { scroller.current?.scrollTo({ top: 0 }); void feed.refetch(); }}>{t("refreshFeed")}</button></div> : null}
      </div>
    </div>
  );
}
