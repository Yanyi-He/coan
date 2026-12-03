"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";
import type { MediaVideo } from "@/lib/media";

export function MediaPlayer({ video, active, preview = false }: { video: MediaVideo; active: boolean; preview?: boolean }) {
  const t = useTranslations("media");
  const ref = useRef<HTMLVideoElement>(null);
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const ticket = useQuery({
    queryKey: ["media-ticket", video.id, retry],
    queryFn: () => api<{ url: string }>(`/media/videos/${video.id}/ticket`),
    enabled: active, staleTime: 5 * 60_000, retry: 1,
  });

  useEffect(() => {
    const element = ref.current;
    if (!element || !active || !ticket.data) return;
    let cancelled = false;
    let dispose: (() => void) | undefined;
    setFailed(false);
    const src = ticket.data.url;
    const play = () => {
      if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches && !preview) void element.play().catch(() => {});
    };
    if (element.canPlayType("application/vnd.apple.mpegurl")) {
      element.src = src;
      play();
    } else {
      void import("hls.js").then(({ default: Hls }) => {
        if (cancelled) return;
        if (!Hls.isSupported()) { setFailed(true); return; }
        const player = new Hls({ maxBufferLength: 15, maxMaxBufferLength: 30, backBufferLength: 5, maxBufferSize: 16 * 1024 * 1024 });
        let recovery = 0;
        player.loadSource(src);
        player.attachMedia(element);
        player.on(Hls.Events.MANIFEST_PARSED, play);
        player.on(Hls.Events.ERROR, (_, data) => {
          if (!data.fatal) return;
          if (data.type === Hls.ErrorTypes.MEDIA_ERROR && recovery++ < 1) player.recoverMediaError();
          else { setFailed(true); player.destroy(); }
        });
        dispose = () => player.destroy();
      }).catch(() => { if (!cancelled) setFailed(true); });
    }
    return () => { cancelled = true; dispose?.(); element.pause(); element.removeAttribute("src"); element.load(); };
  }, [active, ticket.data, preview]);

  useEffect(() => {
    const element = ref.current;
    if (!element || !active || preview) return;
    const session = crypto.randomUUID();
    let playingSince: number | null = null;
    let waitingSince: number | null = null;
    let watched = 0;
    let buffered = 0;
    const checkpoint = () => {
      if (playingSince !== null) { watched += performance.now() - playingSince; playingSince = performance.now(); }
    };
    const send = (kind: string) => {
      checkpoint();
      void api("/media/observations", { method: "POST", keepalive: true, json: { events: [{ event_id: crypto.randomUUID(), video_id: video.id,
        session_id: session, kind, watched_ms: Math.min(180000, Math.round(watched)), buffering_ms: Math.min(180000, Math.round(buffered)), occurred_at: new Date().toISOString() }] } }).catch(() => {});
    };
    const onPlay = () => { if (waitingSince !== null) { buffered += performance.now() - waitingSince; waitingSince = null; } playingSince = performance.now(); send("play"); };
    const onPause = () => { checkpoint(); playingSince = null; send("pause"); };
    const onWaiting = () => { checkpoint(); playingSince = null; waitingSince ??= performance.now(); };
    const onEnded = () => { checkpoint(); playingSince = null; send("complete"); };
    const onError = () => send("error");
    element.addEventListener("playing", onPlay); element.addEventListener("pause", onPause); element.addEventListener("waiting", onWaiting);
    element.addEventListener("ended", onEnded); element.addEventListener("error", onError);
    const interval = window.setInterval(() => { if (playingSince !== null) send("heartbeat"); }, 10000);
    return () => {
      clearInterval(interval); checkpoint(); playingSince = null;
      if (watched > 0) send("pause");
      element.removeEventListener("playing", onPlay); element.removeEventListener("pause", onPause); element.removeEventListener("waiting", onWaiting);
      element.removeEventListener("ended", onEnded); element.removeEventListener("error", onError);
    };
  }, [active, preview, video.id]);

  return <div className="media-player" aria-label={video.title}>
    {active ? <video ref={ref} controls playsInline muted preload="metadata" poster={video.poster_url ?? undefined} aria-label={video.title}
      onError={() => setFailed(true)} onWaiting={(e) => e.currentTarget.setAttribute("aria-busy", "true")} onPlaying={(e) => e.currentTarget.removeAttribute("aria-busy")} />
      : video.poster_url ? <img src={video.poster_url} alt="" loading="lazy" className="media-player__poster" /> : <div className="media-player__rest" />}
    {active && (failed || ticket.isError) ? <div className="media-player__message" role="alert"><p>{t("playbackError")}</p><button type="button" className="c-btn c-btn--action" onClick={() => { setFailed(false); setRetry((n) => n + 1); }}>{t("retry")}</button></div>
      : active && ticket.isPending ? <div className="media-player__message" role="status">{t("preparingPlayback")}</div> : null}
  </div>;
}
