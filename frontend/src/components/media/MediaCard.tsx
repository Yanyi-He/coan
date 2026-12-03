"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { Avatar } from "@/components/ui/Avatar";
import { Icon } from "@/components/ui/Icon";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api";
import type { MediaVideo } from "@/lib/media";

import { MediaPlayer } from "./MediaPlayer";
import { VideoComments } from "./VideoComments";

export function MediaCard({ video, signedIn, viewerId, active, onVisible }: {
  video: MediaVideo; signedIn: boolean; viewerId?: number; active: boolean; onVisible: (id: string, visible: boolean) => void;
}) {
  const t = useTranslations("media");
  const locale = useLocale();
  const screen = useRef<HTMLDivElement>(null);
  const article = useRef<HTMLElement>(null);
  const [comments, setComments] = useState(false);
  const [report, setReport] = useState(false);
  const [reason, setReason] = useState("");
  const [shareState, setShareState] = useState<"" | "copied" | "failed">("");
  const client = useQueryClient();
  useEffect(() => {
    const element = screen.current;
    if (!element) return;
    const observer = new IntersectionObserver(([entry]) => onVisible(video.id, entry.isIntersecting && entry.intersectionRatio >= .55), { threshold: [.1, .55, .8] });
    observer.observe(element);
    return () => observer.disconnect();
  }, [video.id, onVisible]);
  const like = useMutation({ mutationFn: () => api(`/media/videos/${video.id}/like`, { method: video.viewer_liked ? "DELETE" : "PUT", json: {} }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["media-feed"] }),
  });
  const follow = useMutation({ mutationFn: () => api(`/media/creators/${video.creator.id}/follow`, { method: video.viewer_following ? "DELETE" : "PUT", json: {} }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["media-feed"] }),
  });
  const sendReport = useMutation({ mutationFn: () => api(`/media/videos/${video.id}/report`, { method: "POST", json: { reason } }), onSuccess: () => setReason("") });
  const name = video.creator.display_name || video.creator.username;
  const next = () => article.current?.nextElementSibling?.scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  const share = async () => {
    try {
      const url = `${window.location.origin}/${locale}/media/${video.id}`;
      if (navigator.share) await navigator.share({ title: video.title, url });
      else { await navigator.clipboard.writeText(url); setShareState("copied"); }
    } catch (error) { if (!(error instanceof DOMException && error.name === "AbortError")) setShareState("failed"); }
  };
  return <article ref={article} className="media-card" tabIndex={0} aria-label={video.title} onKeyDown={(e) => { if (e.target === e.currentTarget && e.key === "ArrowDown") { e.preventDefault(); next(); } }}>
    <div className="media-card__screen" ref={screen}><MediaPlayer video={video} active={active} /></div>
    <div className="media-card__details">
      <div className="media-creator"><Avatar name={name} src={video.creator.avatar} /><div><strong>{name}</strong><span>{t(`categories.${video.category}`)}</span></div></div>
      <h2>{video.title}</h2>
      {video.description ? <p className="media-caption">{video.description}</p> : null}
      <div className="media-actions">
        {signedIn ? <button type="button" aria-pressed={video.viewer_liked} disabled={like.isPending} onClick={() => like.mutate()}><Icon name="thumbUp" /><span>{video.like_count} {t("likes")}</span></button>
          : <Link href="/login?next=/media"><Icon name="thumbUp" /><span>{video.like_count} {t("likes")}</span></Link>}
        <button type="button" aria-expanded={comments} onClick={() => setComments(!comments)}><Icon name="chat" /><span>{video.comment_count} {t("comments")}</span></button>
        <button type="button" onClick={() => void share()}><Icon name="external" /><span>{t("share")}</span></button>
      </div>
      {like.isError || follow.isError ? <p role="alert" className="media-error">{t("actionError")}</p> : null}
      {shareState ? <p role="status">{shareState === "copied" ? t("linkCopied") : t("actionError")}</p> : null}
      <div className="media-card__follow">
        {viewerId !== video.creator.id ? signedIn ? <button className="c-btn c-btn--secondary c-btn--sm" disabled={follow.isPending} onClick={() => follow.mutate()}>{video.viewer_following ? t("followingCreator") : t("follow")}</button>
          : <Link className="c-btn c-btn--secondary c-btn--sm" href="/login?next=/media">{t("follow")}</Link> : null}
        {signedIn ? <button className="media-text-button" aria-expanded={report} onClick={() => setReport(!report)}>{t("report")}</button> : null}
      </div>
      {report ? <form className="media-report" onSubmit={(e) => { e.preventDefault(); sendReport.mutate(); }}>
        <label htmlFor={`report-${video.id}`}>{t("reportReason")}</label><textarea className="c-textarea" id={`report-${video.id}`} value={reason} maxLength={500} required onChange={(e) => setReason(e.target.value)} />
        <button className="c-btn c-btn--secondary c-btn--sm" disabled={sendReport.isPending || !reason.trim()}>{t("sendReport")}</button>
        {sendReport.isSuccess ? <p role="status">{t("reportReceived")}</p> : sendReport.isError ? <p role="alert">{t("actionError")}</p> : null}
      </form> : null}
      {comments ? <VideoComments id={video.id} signedIn={signedIn} /> : null}
      <button type="button" className="media-next" onClick={next}><span>{t("nextVideo")}</span><Icon name="arrowDown" /></button>
    </div>
  </article>;
}
