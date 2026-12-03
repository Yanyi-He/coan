"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { track } from "@/lib/media-events";
import { type ApiVideo, chooseRendition, mediaApi, type Playback, supportsHevc } from "@/lib/media";

/**
 * Short-video player. Only the active card holds a playing <video>; the next card preloads
 * its first segment so swiping feels instant. Sources are signed MP4 URLs straight from
 * object storage (moov atom first), picked per screen size and network.
 */
export function MediaPlayer({ video, active, preload = false, requestId = "", muted, onMutedChange, onDoubleTap, preview = false }: {
  video: ApiVideo; active: boolean; preload?: boolean; requestId?: string; muted: boolean;
  onMutedChange?: (muted: boolean) => void; onDoubleTap?: () => void; preview?: boolean;
}) {
  const t = useTranslations("media");
  const ref = useRef<HTMLVideoElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const [paused, setPaused] = useState(false);
  const [failed, setFailed] = useState(false);
  const [progress, setProgress] = useState(0);
  const lastTap = useRef(0);
  // The feed inlines signed URLs, so the first clip needs no extra round trip. The playback
  // endpoint is only used when they are missing (studio preview) or have expired.
  const [refresh, setRefresh] = useState(false);
  const inline = !refresh && video.renditions?.length ? video.renditions : null;
  const playback = useQuery({
    queryKey: ["media-playback", video.id],
    queryFn: () => mediaApi<Playback>(`/videos/${video.id}/playback`),
    enabled: (active || preload) && !inline,
    staleTime: 20 * 60_000, // signed URLs live 30 minutes
    retry: 1,
  });
  const renditions = inline ?? playback.data?.renditions;
  const [source, setSource] = useState<{ url: string; name: string } | null>(null);

  useEffect(() => {
    if (!renditions || !box.current) return;
    const pick = chooseRendition(renditions, box.current.clientHeight || 640, supportsHevc());
    if (pick) setSource({ url: pick.url, name: pick.name });
  }, [renditions]);

  // Play/pause follows visibility; autoplay is muted and skipped for reduced-motion users.
  useEffect(() => {
    const el = ref.current;
    if (!el || !source) return;
    if (!active) {
      el.pause();
      return;
    }
    setPaused(false);
    if (preview || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setPaused(true);
      return;
    }
    el.play().catch(() => setPaused(true));
  }, [active, source, preview]);

  // Telemetry: time to first frame, stalls, progress and completion, keyed to the feed request.
  useEffect(() => {
    const el = ref.current;
    if (!el || !active || !source || preview) return;
    const started = performance.now();
    let firstFrame = false;
    let stallStart: number | null = null;
    let watched = 0;
    let last = el.currentTime;
    const base = { video_id: video.id, request_id: requestId, rendition: source.name, duration_ms: video.duration_ms };
    const onPlaying = () => {
      if (stallStart !== null) {
        track({ ...base, kind: "stall", stall_ms: Math.round(performance.now() - stallStart) });
        stallStart = null;
      }
      if (!firstFrame) {
        firstFrame = true;
        track({ ...base, kind: "play", ttff_ms: Math.round(performance.now() - started) });
      }
    };
    const onWaiting = () => { if (firstFrame) stallStart ??= performance.now(); };
    const onTime = () => {
      const d = el.currentTime - last;
      if (d > 0 && d < 1.5) watched += d * 1000;
      last = el.currentTime;
      setProgress(el.duration ? el.currentTime / el.duration : 0);
    };
    const onEnded = () => track({ ...base, kind: "complete", watched_ms: Math.round(watched) });
    const onError = () => {
      if (!refresh && video.renditions?.length) { setRefresh(true); return; } // inline URL expired: fetch fresh ones
      setFailed(true);
      track({ ...base, kind: "error" });
    };
    const beat = window.setInterval(() => { if (!el.paused) track({ ...base, kind: "progress", watched_ms: Math.round(watched) }); }, 10_000);
    el.addEventListener("playing", onPlaying);
    el.addEventListener("waiting", onWaiting);
    el.addEventListener("timeupdate", onTime);
    el.addEventListener("ended", onEnded);
    el.addEventListener("error", onError);
    return () => {
      window.clearInterval(beat);
      el.removeEventListener("playing", onPlaying);
      el.removeEventListener("waiting", onWaiting);
      el.removeEventListener("timeupdate", onTime);
      el.removeEventListener("ended", onEnded);
      el.removeEventListener("error", onError);
      if (watched > 0 && !el.ended) track({ ...base, kind: "pause", watched_ms: Math.round(watched) });
    };
  }, [active, source, preview, requestId, video.id, video.duration_ms, refresh, video.renditions?.length]);

  const toggle = () => {
    const el = ref.current;
    if (!el) return;
    if (el.paused) {
      void el.play();
      setPaused(false);
    } else {
      el.pause();
      setPaused(true);
    }
  };
  const tap = () => {
    const now = Date.now();
    if (now - lastTap.current < 280 && onDoubleTap) {
      onDoubleTap();
      lastTap.current = 0;
      return;
    }
    lastTap.current = now;
    window.setTimeout(() => { if (lastTap.current === now) toggle(); }, 290);
  };
  const poster = playback.data?.poster_url || video.poster_url || undefined;

  return (
    <div className="sv-player" ref={box}>
      {(active || preload) && source ? (
        <video ref={ref} className="sv-player__video" src={source.url} poster={poster} playsInline loop={!preview} muted={muted}
          preload={active ? "auto" : "metadata"} aria-label={video.title} controls={preview} onClick={preview ? undefined : tap}
          onKeyDown={(e) => {
            if (e.key === " " || e.key === "k") { e.preventDefault(); toggle(); }
            if (e.key === "m") onMutedChange?.(!muted);
          }} tabIndex={active ? 0 : -1} />
      ) : poster ? <img className="sv-player__video" src={poster} alt="" loading="lazy" /> : <div className="sv-player__video sv-player__rest" />}
      {active && !preview ? (
        <>
          {paused && !failed ? (
            <button type="button" className="sv-player__play" onClick={toggle} aria-label={t("play")}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z" fill="currentColor" /></svg>
            </button>
          ) : null}
          <button type="button" className="sv-player__mute" onClick={() => onMutedChange?.(!muted)} aria-pressed={!muted} aria-label={muted ? t("unmute") : t("mute")}>
            <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
              <path d="M4 9.5h3.5L12 6v12l-4.5-3.5H4z" fill="currentColor" stroke="none" />
              {muted ? <path d="M16 9.5l5 5m0-5l-5 5" /> : <path d="M16 9a4.5 4.5 0 010 6m2.5-8.5a8 8 0 010 11" />}
            </svg>
          </button>
          <div className="sv-player__progress" aria-hidden="true"><span style={{ transform: `scaleX(${progress})` }} /></div>
        </>
      ) : null}
      {active && (failed || playback.isError) ? (
        <div className="sv-player__message" role="alert">
          <p>{t("playbackError")}</p>
          <button type="button" className="c-btn c-btn--secondary c-btn--sm" onClick={() => { setFailed(false); void playback.refetch(); }}>{t("retry")}</button>
        </div>
      ) : active && !source ? <div className="sv-player__message" role="status"><span className="sv-spinner" /></div> : null}
    </div>
  );
}
