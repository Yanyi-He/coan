"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { Link } from "@/i18n/navigation";
import { mediaApi, type MediaVideo } from "@/lib/media";

import { MediaPlayer } from "./MediaPlayer";
import { VideoComments } from "./VideoComments";

function compact(n: number, locale: string) {
  return new Intl.NumberFormat(locale, { notation: "compact", maximumFractionDigits: 1 }).format(n);
}

/** One full-screen slide: player, the action rail on the right, the caption bottom-left. */
export function MediaCard({ video, signedIn, viewerId, active, preload, muted, onMutedChange, onVisible }: {
  video: MediaVideo; signedIn: boolean; viewerId?: number; active: boolean; preload: boolean; muted: boolean;
  onMutedChange: (m: boolean) => void; onVisible: (id: string, visible: boolean) => void;
}) {
  const t = useTranslations("media");
  const locale = useLocale();
  const slide = useRef<HTMLElement>(null);
  const [liked, setLiked] = useState(video.viewer_liked);
  const [likes, setLikes] = useState(video.like_count);
  const [following, setFollowing] = useState(video.viewer_following);
  const [commentCount, setCommentCount] = useState(video.comment_count);
  const [panel, setPanel] = useState<"" | "comments" | "more">("");
  const [burst, setBurst] = useState(0);
  const [notice, setNotice] = useState("");
  const client = useQueryClient();

  useEffect(() => {
    const el = slide.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => onVisible(video.id, (e?.intersectionRatio ?? 0) >= 0.6), { threshold: [0, 0.6, 1] });
    io.observe(el);
    return () => io.disconnect();
  }, [video.id, onVisible]);

  const q = `?request_id=${encodeURIComponent(video.request_id)}`;
  const like = useMutation({
    mutationFn: (next: boolean) => mediaApi<{ like_count: number }>(`/videos/${video.id}/like${q}`, { method: next ? "PUT" : "DELETE" }),
    onMutate: (next) => { setLiked(next); setLikes((n) => Math.max(0, n + (next ? 1 : -1))); },
    onError: (_e, next) => { setLiked(!next); setLikes((n) => Math.max(0, n + (next ? -1 : 1))); setNotice(t("actionError")); },
    onSuccess: (data) => setLikes(data.like_count),
  });
  const follow = useMutation({
    mutationFn: (next: boolean) => mediaApi(`/creators/${video.creator.id}/follow?video_id=${video.id}&request_id=${encodeURIComponent(video.request_id)}`, { method: next ? "PUT" : "DELETE" }),
    onMutate: (next) => setFollowing(next),
    onError: (_e, next) => { setFollowing(!next); setNotice(t("actionError")); },
    onSettled: () => client.invalidateQueries({ queryKey: ["media-feed", "following"] }),
  });
  const [reason, setReason] = useState("");
  const report = useMutation({
    mutationFn: () => mediaApi(`/videos/${video.id}/report`, { method: "POST", json: { reason } }),
    onSuccess: () => { setReason(""); setPanel(""); setNotice(t("reportReceived")); },
    onError: () => setNotice(t("actionError")),
  });

  const name = video.creator.display_name || video.creator.username || t("member");
  const own = viewerId === video.creator.id;
  const loginHref = "/login?next=/media";
  const doubleTapLike = () => {
    setBurst((n) => n + 1);
    if (signedIn && !liked) like.mutate(true);
  };
  const share = async () => {
    const url = `${window.location.origin}/${locale}/media?v=${video.id}`;
    try {
      if (navigator.share) await navigator.share({ title: video.title, url });
      else { await navigator.clipboard.writeText(url); setNotice(t("linkCopied")); }
    } catch (error) {
      if (!(error instanceof DOMException && error.name === "AbortError")) setNotice(t("actionError"));
    }
  };
  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(""), 2400);
    return () => window.clearTimeout(timer);
  }, [notice]);

  return (
    <article ref={slide} className="sv-slide" aria-label={video.title} data-active={active || undefined}>
      <div className="sv-stage">
        <MediaPlayer video={video} active={active} preload={preload} requestId={video.request_id} muted={muted}
          onMutedChange={onMutedChange} onDoubleTap={doubleTapLike} />
        {burst ? <span key={burst} className="sv-heart-burst" aria-hidden="true" /> : null}

        <div className="sv-caption">
          <p className="sv-caption__author">@{name}</p>
          <h2 className="sv-caption__title">{video.title}</h2>
          {video.description ? <p className="sv-caption__text">{video.description}</p> : null}
          <p className="sv-caption__meta">{t(`categories.${video.category}`)}</p>
        </div>

        <nav className="sv-rail" aria-label={t("actions")}>
          <div className="sv-rail__creator">
            <span className="sv-avatar">{video.creator.avatar ? <img src={video.creator.avatar} alt="" /> : name.slice(0, 1)}</span>
            {!own ? (signedIn ? (
              <button type="button" className="sv-follow" data-on={following || undefined} disabled={follow.isPending}
                onClick={() => follow.mutate(!following)} aria-pressed={following} aria-label={following ? t("unfollow", { name }) : t("follow", { name })}>
                {following ? "✓" : "+"}
              </button>
            ) : <Link className="sv-follow" href={loginHref} aria-label={t("follow", { name })}>+</Link>) : null}
          </div>
          {signedIn ? (
            <button type="button" className="sv-action" data-on={liked || undefined} aria-pressed={liked} aria-label={`${t("likes")} ${likes}`} onClick={() => like.mutate(!liked)}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.5s-7.5-4.6-9.2-9.1C1.6 8.2 3.6 4.5 7.2 4.5c2 0 3.6 1.1 4.8 2.8 1.2-1.7 2.8-2.8 4.8-2.8 3.6 0 5.6 3.7 4.4 6.9-1.7 4.5-9.2 9.1-9.2 9.1z" /></svg>
              <span>{compact(likes, locale)}</span><span className="u-visually-hidden">{t("likes")}</span>
            </button>
          ) : (
            <Link className="sv-action" href={loginHref} aria-label={`${t("likes")} ${likes}`}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.5s-7.5-4.6-9.2-9.1C1.6 8.2 3.6 4.5 7.2 4.5c2 0 3.6 1.1 4.8 2.8 1.2-1.7 2.8-2.8 4.8-2.8 3.6 0 5.6 3.7 4.4 6.9-1.7 4.5-9.2 9.1-9.2 9.1z" /></svg>
              <span>{compact(likes, locale)}</span><span className="u-visually-hidden">{t("likes")}</span>
            </Link>
          )}
          <button type="button" className="sv-action" aria-expanded={panel === "comments"} aria-label={`${t("comments")} ${commentCount}`} onClick={() => setPanel(panel === "comments" ? "" : "comments")}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5.5h16v10.5H10l-4.5 3.5V16H4z" /></svg>
            <span>{compact(commentCount, locale)}</span><span className="u-visually-hidden">{t("comments")}</span>
          </button>
          <button type="button" className="sv-action" aria-label={t("share")} onClick={() => void share()}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M13.5 4.5l7 7-7 7v-4c-5 0-8 1.5-10 5 .5-5.5 3.5-9.5 10-10z" /></svg>
            <span>{t("share")}</span>
          </button>
          {signedIn && !own ? (
            <button type="button" className="sv-action sv-action--quiet" aria-expanded={panel === "more"} aria-label={t("more")} onClick={() => setPanel(panel === "more" ? "" : "more")}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="6" cy="12" r="1.6" /><circle cx="12" cy="12" r="1.6" /><circle cx="18" cy="12" r="1.6" /></svg>
              <span className="u-visually-hidden">{t("more")}</span>
            </button>
          ) : null}
        </nav>

        {notice ? <p className="sv-toast" role="status">{notice}</p> : null}
      </div>

      {panel === "comments" ? (
        <aside className="sv-sheet" aria-label={t("comments")}>
          <header className="sv-sheet__head"><h3>{t("commentsCount", { count: commentCount })}</h3>
            <button type="button" className="sv-sheet__close" onClick={() => setPanel("")} aria-label={t("close")}>×</button></header>
          <VideoComments id={video.id} signedIn={signedIn} onPosted={() => setCommentCount((n) => n + 1)} />
        </aside>
      ) : null}
      {panel === "more" ? (
        <aside className="sv-sheet sv-sheet--short" aria-label={t("report")}>
          <header className="sv-sheet__head"><h3>{t("report")}</h3>
            <button type="button" className="sv-sheet__close" onClick={() => setPanel("")} aria-label={t("close")}>×</button></header>
          <form className="sv-report" onSubmit={(e) => { e.preventDefault(); report.mutate(); }}>
            <label htmlFor={`report-${video.id}`}>{t("reportReason")}</label>
            <textarea id={`report-${video.id}`} className="c-textarea" rows={3} maxLength={500} required value={reason} onChange={(e) => setReason(e.target.value)} />
            <button className="c-btn c-btn--secondary" disabled={report.isPending || !reason.trim()}>{t("sendReport")}</button>
          </form>
        </aside>
      ) : null}
    </article>
  );
}
