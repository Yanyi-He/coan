export const MEDIA_CATEGORIES = ["community", "life", "language", "careers"] as const;
export type MediaCategory = typeof MEDIA_CATEGORIES[number];
export type MediaState = "initializing" | "uploading" | "queued" | "processing" | "ready" | "pending_review" | "published" | "rejected" | "failed" | "withdrawn";
export interface MediaCreator { id: number; username: string; display_name: string; avatar: string | null }
export interface MediaVideo {
  id: string; title: string; description: string; category: MediaCategory; language: string;
  creator: MediaCreator; state: MediaState; duration_ms: number; width: number; height: number;
  published_at: string | null; poster_url: string | null; like_count: number; comment_count: number;
  viewer_liked: boolean; viewer_following: boolean;
}
export interface CreatorVideo extends MediaVideo {
  created_at: string; source_bytes: number; review_note: string;
  quality: { warnings?: string[] };
  job: { state: string; attempts: number; error_code: string } | null;
}
export interface MediaFeedPage { results: MediaVideo[]; next_cursor: string | null }
export interface MediaComment { id: string; body: string; author: MediaCreator; created_at: string }
export interface UploadSession {
  id: string; state: MediaState; part_size: number; part_count: number; expires_at: string;
  completed: boolean; aborted: boolean; parts?: { number: number; etag: string; bytes: number }[];
}
export const MAX_MEDIA_BYTES = 256 * 1024 * 1024;
export const MAX_FEED_ITEMS = 120;
export const ACCEPTED_MEDIA_TYPES = ["video/mp4", "video/webm", "video/quicktime"];

export function validMediaFile(file: Pick<File, "size" | "type">): "size" | "type" | null {
  if (!file.size || file.size > MAX_MEDIA_BYTES) return "size";
  return ACCEPTED_MEDIA_TYPES.includes(file.type) ? null : "type";
}

/** Never trust an absolute pagination URL to choose the BFF destination. */
export function mediaPagePath(next: string | null, resource: "mine" | "review" | `videos/${string}/comments`): string | undefined {
  if (!next) return undefined;
  const url = new URL(next, "https://coan.invalid");
  if (url.pathname !== `/api/v1/media/${resource}` && url.pathname !== `/media/${resource}`) throw new Error("Invalid media pagination path");
  return `/media/${resource}${url.search}`;
}
