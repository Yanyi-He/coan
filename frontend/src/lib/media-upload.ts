"use client";

import { mediaApi, type UploadSession, validMediaFile } from "./media";

export interface UploadDraft { id?: string; fingerprint: string; key: string; request: UploadMetadata & { source_bytes: number; content_type: string } }
export interface UploadMetadata { title: string; description: string; category: string; language: string; rights_confirmed: boolean }
interface Options {
  file: File; metadata: UploadMetadata; previous: UploadDraft | null; signal: AbortSignal;
  onSession: (draft: UploadDraft) => void;
  onProgress: (finished: number, total: number) => void;
}

/** A bounded fingerprint detects accidentally resuming with another local file. No file bytes are persisted. */
export async function fileFingerprint(file: File): Promise<string> {
  const edges = await new Blob([file.slice(0, 1024 * 1024), file.slice(Math.max(0, file.size - 1024 * 1024))]).arrayBuffer();
  const digest = await crypto.subtle.digest("SHA-256", edges);
  return `${file.size}:${file.lastModified}:${Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("")}`;
}

async function sendPart(url: string, body: Blob, signal: AbortSignal): Promise<string> {
  for (let attempt = 0; attempt < 3; attempt++) {
    signal.throwIfAborted();
    try {
      const response = await fetch(url, { method: "PUT", body, signal, credentials: "omit", referrerPolicy: "no-referrer" });
      if (!response.ok) throw new Error("part_failed");
      const etag = response.headers.get("ETag");
      if (!etag) throw new Error("etag_unavailable");
      return etag;
    } catch {
      signal.throwIfAborted();
      if (attempt === 2) throw new Error("part_failed");
      await new Promise<void>((resolve, reject) => {
        const abort = () => { clearTimeout(timer); reject(new DOMException("Paused", "AbortError")); };
        const timer = window.setTimeout(() => { signal.removeEventListener("abort", abort); resolve(); }, 500 * 2 ** attempt);
        signal.addEventListener("abort", abort, { once: true });
      });
    }
  }
  throw new Error("part_failed");
}

export async function uploadVideo({ file, metadata, previous, signal, onSession, onProgress }: Options): Promise<string> {
  if (validMediaFile(file)) throw new Error("invalid_file");
  const fingerprint = await fileFingerprint(file);
  signal.throwIfAborted();
  if (previous && previous.fingerprint !== fingerprint) throw new Error("different_file");
  const draft: UploadDraft = previous ?? { fingerprint, key: crypto.randomUUID(), request: { ...metadata, source_bytes: file.size, content_type: file.type } };
  // Persist the request key before the API call: a lost start response must not create another upload.
  onSession(draft);
  const session = draft.id
    ? await mediaApi<UploadSession>(`/uploads/${draft.id}`, { signal })
    : await mediaApi<UploadSession>("/uploads", { method: "POST", signal, headers: { "Idempotency-Key": draft.key }, json: draft.request });
  const id = session.video_id;
  onSession({ ...draft, id });
  if (session.completed) return id;
  if (session.aborted || session.expires_at_ms <= Date.now()) throw new Error("upload_closed");
  const completed = new Map((session.parts ?? []).map((p) => [p.number, p.etag]));
  const missing = Array.from({ length: session.part_count }, (_, i) => i + 1).filter((n) => !completed.has(n));
  onProgress(completed.size, session.part_count);
  if (missing.length) {
    let next = 0;
    const group = new AbortController();
    const pause = () => group.abort();
    signal.addEventListener("abort", pause, { once: true });
    try {
      const results = await Promise.allSettled(Array.from({ length: Math.min(3, missing.length) }, async () => {
        try {
          while (next < missing.length) {
            group.signal.throwIfAborted();
            const number = missing[next++];
            if (number === undefined) break;
            // Sign immediately before each transfer, so slow uploads do not use expired URLs.
            const signed = await mediaApi<{ parts: { number: number; url: string }[] }>(`/uploads/${id}/parts`, { method: "POST", json: { numbers: [number] }, signal: group.signal });
            const start = (number - 1) * session.part_size;
            const url = signed.parts[0]?.url;
            if (!url) throw new Error("part_failed");
            const etag = await sendPart(url, file.slice(start, Math.min(start + session.part_size, file.size)), group.signal);
            completed.set(number, etag);
            onProgress(completed.size, session.part_count);
          }
        } catch (error) { group.abort(); throw error; }
      }));
      const failed = results.find((r): r is PromiseRejectedResult => r.status === "rejected");
      if (failed) throw failed.reason;
    } finally { signal.removeEventListener("abort", pause); }
  }
  await mediaApi(`/uploads/${id}/complete`, { method: "POST", signal,
    json: { parts: [...completed].sort(([a], [b]) => a - b).map(([number, etag]) => ({ number, etag })) },
  });
  return id;
}
