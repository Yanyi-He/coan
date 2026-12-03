"use client";

import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { LoadState } from "@/components/ui/LoadState";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { MAX_FEED_ITEMS, MEDIA_CATEGORIES, type MediaFeedPage } from "@/lib/media";

import { MediaCard } from "./MediaCard";

export function MediaFeed({ signedIn, viewerId, mode, category }: { signedIn: boolean; viewerId?: number; mode: string; category: string }) {
  const t = useTranslations("media");
  const [active, setActive] = useState<string | null>(null);
  const tail = useRef<HTMLDivElement>(null);
  const top = useRef<HTMLDivElement>(null);
  const queryKey = ["media-feed", mode, category, viewerId];
  const client = useQueryClient();
  const feed = useInfiniteQuery({ queryKey, initialPageParam: "",
    queryFn: ({ pageParam }) => {
      const query = new URLSearchParams({ mode, category, page_size: "8" });
      if (pageParam) query.set("cursor", pageParam);
      return api<MediaFeedPage>(`/media/feed?${query}`);
    },
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    enabled: mode !== "following" || signedIn, retry: 1, gcTime: 120000,
  });
  const videos = [...new Map((feed.data?.pages.flatMap((page) => page.results) ?? []).map((video) => [video.id, video])).values()].slice(0, MAX_FEED_ITEMS);
  const onVisible = useCallback((id: string, visible: boolean) => setActive((previous) => visible ? id : previous === id ? null : previous), []);
  useEffect(() => {
    const element = tail.current;
    if (!element || !feed.hasNextPage || feed.isFetchingNextPage || feed.isFetchNextPageError || videos.length >= MAX_FEED_ITEMS) return;
    const observer = new IntersectionObserver(([entry]) => { if (entry.isIntersecting) void feed.fetchNextPage(); }, { rootMargin: "250px" });
    observer.observe(element);
    return () => observer.disconnect();
  }, [feed.hasNextPage, feed.isFetchingNextPage, feed.isFetchNextPageError, feed.fetchNextPage, videos.length]);
  const filterHref = (nextMode: string, nextCategory: string) => `/media?${new URLSearchParams({ mode: nextMode, ...(nextCategory ? { category: nextCategory } : {}) })}`;
  return <div className="l-container media-browser" ref={top}>
    <div className="media-filters">
      <nav className="c-tabs" aria-label={t("feedTabs")}><Link href={filterHref("latest", category)} aria-current={mode === "latest" ? "page" : undefined}>{t("latest")}</Link><Link href={filterHref("following", category)} aria-current={mode === "following" ? "page" : undefined}>{t("following")}</Link></nav>
      <nav className="media-topics" aria-label={t("topics")}><Link href={filterHref(mode, "")} aria-current={!category ? "page" : undefined}>{t("allTopics")}</Link>{MEDIA_CATEGORIES.map((topic) => <Link key={topic} href={filterHref(mode, topic)} aria-current={category === topic ? "page" : undefined}>{t(`categories.${topic}`)}</Link>)}</nav>
    </div>
    {mode === "following" && !signedIn ? <LoadState title={t("followingSignIn")} body={t("followingSignInBody")}><Link className="c-btn c-btn--action" href="/login?next=/media?mode=following">{t("signIn")}</Link></LoadState>
      : feed.isPending ? <div className="media-loading" role="status" aria-busy="true"><p>{t("loading")}</p><div className="c-skeleton" /></div>
        : feed.isError && !videos.length ? <LoadState title={t("feedError")} body={t("feedErrorBody")} error><button className="c-btn" disabled={feed.isFetching} onClick={() => void feed.refetch()}>{feed.isFetching ? t("loading") : t("retry")}</button></LoadState>
          : !videos.length ? <section className="media-empty"><div className="media-empty__mark" aria-hidden="true"><svg width="52" height="52" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.4"><rect x="3" y="3" width="18" height="18" rx="3" /><path d="m10 8 6 4-6 4Z" /></svg></div><h2>{mode === "following" ? t("emptyFollowing") : category ? t("emptyCategory") : t("emptyTitle")}</h2><p>{mode === "following" ? t("emptyFollowingBody") : t("emptyBody")}</p><div className="l-cluster"><Link className="c-btn c-btn--action" href={mode === "following" || category ? "/media" : "/media/studio"}>{mode === "following" || category ? t("browseAll") : t("shareVideo")}</Link><Link className="text-link" href="/events">{t("meetInPerson")}</Link></div></section>
            : <div className="media-stream">{videos.map((video) => <MediaCard key={video.id} video={video} signedIn={signedIn} viewerId={viewerId} active={active === video.id} onVisible={onVisible} />)}</div>}
    {feed.isFetchNextPageError ? <LoadState title={t("moreError")} error><button className="c-btn c-btn--secondary" disabled={feed.isFetchingNextPage} onClick={() => void feed.fetchNextPage()}>{t("retry")}</button></LoadState> : null}
    {feed.isFetchingNextPage ? <p className="media-page-status" role="status">{t("loadingMore")}</p> : null}
    {feed.hasNextPage && videos.length < MAX_FEED_ITEMS && !feed.isFetchNextPageError ? <div ref={tail} className="media-page-status"><button className="c-btn c-btn--secondary" disabled={feed.isFetchingNextPage} onClick={() => void feed.fetchNextPage()}>{t("loadMore")}</button></div> : null}
    {feed.hasNextPage && videos.length >= MAX_FEED_ITEMS ? <div className="media-page-status"><p>{t("sessionLimit")}</p><button className="c-btn c-btn--secondary" onClick={() => { setActive(null); void client.resetQueries({ queryKey }); top.current?.scrollIntoView({ block: "start" }); }}>{t("refreshFeed")}</button></div> : null}
    <aside className="media-community-note"><h2>{t("communityTitle")}</h2><p>{t("communityBody")}</p><Link className="text-link" href="/media/studio">{t("openStudio")}</Link></aside>
  </div>;
}
