"use client";

import { ApiError, type ErrorBody } from "./errors";

/**
 * Community videos are served by Shortloop, a separate short-video platform. The browser
 * talks to it only through COAN's /api/media proxy, which attaches a short-lived delegated
 * token; JWTs never reach the browser.
 */
export const MEDIA_CATEGORIES = ["community", "life", "language", "careers"] as const;
export type MediaCategory = typeof MEDIA_CATEGORIES[number];
export type MediaState = "initializing" | "uploading" | "queued" | "processing" | "ready" | "pending_review" | "published" | "rejected" | "failed" | "withdrawn";
export type FeedMode = "recommend" | "following" | "latest";

export interface MediaCreator { id: number; username: string; display_name: string; avatar: string }

/** Shortloop's Video record (snake_case JSON from the Thrift IDL). */
export interface ApiVideo {
  id: string; creator_id: number; title: string; description: string; category: MediaCategory; language: string;
  state: MediaState; duration_ms: number; width: number; height: number; published_at_ms: number; created_at_ms: number;
  review_note: string; quality_warnings: string[]; source_bytes: number; poster_url: string;
  job?: { state: string; attempts: number; error_code: string };
  /** Signed play URLs inlined by the feed (like a short-video feed's play_addr). */
  renditions?: Rendition[];
}

export interface FeedItem {
  video: ApiVideo; creator?: MediaCreator; like_count: number; comment_count: number;
  viewer_liked: boolean; viewer_following: boolean; source: string; score: number;
}
export interface FeedPage { items: FeedItem[]; next_cursor: string; request_id: string; experiment: string }
export interface VideoPage { videos: ApiVideo[]; creators: Record<string, MediaCreator>; next_cursor: string }
export interface Rendition { name: string; width: number; height: number; bitrate: number; codec: "h264" | "hevc"; bytes: number; url: string }
export interface Playback { renditions: Rendition[]; poster_url: string; expires_at_ms: number }
export interface MediaComment { id: string; video_id: string; author: MediaCreator; body: string; created_at_ms: number }
export interface CommentPage { comments: MediaComment[]; next_cursor: string }
export interface UploadSession {
  video_id: string; state: MediaState; part_size: number; part_count: number; expires_at_ms: number;
  completed: boolean; aborted: boolean; parts: { number: number; etag: string; bytes: number }[];
}

/** One card in the feed: the video plus the context needed to log engagement against it. */
export interface MediaVideo extends ApiVideo {
  creator: MediaCreator; like_count: number; comment_count: number; viewer_liked: boolean; viewer_following: boolean;
  request_id: string; source: string;
}

export function fromFeed(page: FeedPage): MediaVideo[] {
  return page.items.map((it) => ({
    ...it.video,
    creator: it.creator ?? { id: it.video.creator_id, username: "", display_name: "", avatar: "" },
    like_count: it.like_count, comment_count: it.comment_count, viewer_liked: it.viewer_liked,
    viewer_following: it.viewer_following, request_id: page.request_id, source: it.source,
  }));
}

export const MAX_MEDIA_BYTES = 256 * 1024 * 1024;
export const MAX_FEED_ITEMS = 120;
export const ACCEPTED_MEDIA_TYPES = ["video/mp4", "video/webm", "video/quicktime"];

export function validMediaFile(file: Pick<File, "size" | "type">): "size" | "type" | null {
  if (!file.size || file.size > MAX_MEDIA_BYTES) return "size";
  return ACCEPTED_MEDIA_TYPES.includes(file.type) ? null : "type";
}

/** Browser-side call to Shortloop through the same-origin proxy. */
export async function mediaApi<T>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  const res = await fetch(`/api/media${path}`, {
    ...rest,
    headers: { ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, (data as { error?: ErrorBody }).error);
  return data as T;
}

/**
 * Pick a rendition the way short-video clients do: the smallest one that covers the player's
 * physical height, one step lower on slow or data-saver connections, HEVC when the device
 * decodes it (same quality, fewer bytes).
 */
export function chooseRendition(renditions: Rendition[], playerHeightPx: number, hevc: boolean): Rendition | undefined {
  if (!renditions.length) return undefined;
  const nav = typeof navigator !== "undefined" ? (navigator as Navigator & { connection?: { effectiveType?: string; saveData?: boolean } }) : undefined;
  const slow = nav?.connection?.saveData || ["slow-2g", "2g", "3g"].includes(nav?.connection?.effectiveType ?? "");
  const pool = renditions.filter((r) => r.codec === "h264");
  const sorted = [...(pool.length ? pool : renditions)].sort((a, b) => Math.max(a.width, a.height) - Math.max(b.width, b.height));
  const need = playerHeightPx * (typeof window !== "undefined" ? Math.min(window.devicePixelRatio || 1, 2) : 1);
  let index = sorted.findIndex((r) => Math.max(r.width, r.height) >= need);
  if (index === -1) index = sorted.length - 1;
  if (slow) index = Math.max(0, index - 1);
  const pick = sorted[index];
  if (!pick) return undefined;
  if (hevc) {
    const h = renditions.find((r) => r.codec === "hevc" && r.height === pick.height && r.width === pick.width);
    if (h) return h;
  }
  return pick;
}

export function supportsHevc(): boolean {
  if (typeof document === "undefined") return false;
  const v = document.createElement("video");
  return v.canPlayType('video/mp4; codecs="hvc1"') === "probably" || v.canPlayType('video/mp4; codecs="hvc1.1.6.L93.B0"') === "probably";
}
