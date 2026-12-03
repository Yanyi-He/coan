"use client";

/**
 * Playback telemetry for Shortloop: batched, deduplicable observations (play with time to
 * first frame, progress, completion, stalls). The server trusts none of it for counts or
 * money; it feeds the recommender and quality-of-experience dashboards.
 */
export interface PlaybackEvent {
  event_id: string; video_id: string; request_id: string; session_id: string;
  kind: "play" | "progress" | "complete" | "pause" | "stall" | "error";
  watched_ms?: number; duration_ms?: number; ttff_ms?: number; stall_ms?: number; rendition?: string; occurred_at_ms: number;
}

const queue: PlaybackEvent[] = [];
let timer: number | undefined;
export const SESSION_ID = typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : "00000000-0000-4000-8000-000000000000";

function flush(useKeepalive = false) {
  window.clearTimeout(timer);
  timer = undefined;
  while (queue.length) {
    const batch = queue.splice(0, 50);
    void fetch("/api/media/events", {
      method: "POST", headers: { "Content-Type": "application/json" }, keepalive: useKeepalive,
      body: JSON.stringify({ events: batch }),
    }).catch(() => { /* telemetry is best effort */ });
  }
}

export function track(event: Omit<PlaybackEvent, "event_id" | "session_id" | "occurred_at_ms">) {
  queue.push({ ...event, event_id: crypto.randomUUID(), session_id: SESSION_ID, occurred_at_ms: Date.now() });
  if (queue.length >= 20) flush();
  else timer ??= window.setTimeout(() => flush(), 4000);
}

if (typeof window !== "undefined") {
  window.addEventListener("pagehide", () => flush(true));
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") flush(true); });
}
