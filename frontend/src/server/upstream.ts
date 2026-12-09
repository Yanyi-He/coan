import "server-only";

/**
 * What the BFF tells Django about the browser's request, and the limits on calls to Django.
 *
 * Client IP: in production the only way in is Cloudflare → cloudflared → Caddy → Next.js, and Caddy
 * overwrites X-Real-IP with the visitor's address (deploy/Caddyfile). TRUST_PROXY_HEADERS=1 tells the
 * BFF to believe it and pass it on as X-Forwarded-For, which Django reads with NUM_PROXIES = 1. Without
 * the flag (development, or Next.js reachable some other way) no client address is forwarded, so a
 * visitor cannot pick the address their rate limits are counted against.
 */

/** Largest request body forwarded: a 5 MB résumé plus multipart overhead. Caddy refuses larger first. */
export const MAX_BODY_BYTES = 6 * 1024 * 1024;
/** Time to the first byte of Django's response. Gunicorn kills a worker at 60 s; streams answer at once. */
export const UPSTREAM_TIMEOUT_MS = 30_000;
/** Token refresh; shorter than the refresh lock (session.ts), so a holder never outlives its lock. */
export const REFRESH_TIMEOUT_MS = 5_000;

const REQUEST_ID = /^[A-Za-z0-9._:-]{8,64}$/;

/** Headers for a call to Django, derived from the browser's request headers. */
export function forwardedHeaders(incoming: Headers, trustProxy = process.env.TRUST_PROXY_HEADERS === "1"): Headers {
  const out = new Headers();
  const id = incoming.get("x-request-id");
  out.set("x-request-id", id && REQUEST_ID.test(id) ? id : crypto.randomUUID());
  if (trustProxy) {
    const ip = incoming.get("x-real-ip")?.trim();
    if (ip && /^[0-9a-fA-F.:]{3,45}$/.test(ip)) out.set("x-forwarded-for", ip);
    const proto = incoming.get("x-forwarded-proto");
    if (proto === "https" || proto === "http") out.set("x-forwarded-proto", proto);
  }
  return out;
}

/**
 * Read a request body, giving up as soon as it passes `max` bytes. A body without Content-Length
 * (chunked) is never held in memory beyond the cap.
 */
export async function readCapped(body: ReadableStream<Uint8Array> | null, max = MAX_BODY_BYTES): Promise<ArrayBuffer | null> {
  if (!body) return new ArrayBuffer(0);
  const reader = body.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > max) {
      await reader.cancel().catch(() => undefined);
      return null;
    }
    chunks.push(value);
  }
  const out = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    out.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return out.buffer;
}

/**
 * fetch() that gives up if Django has not started answering within `ms`. Once the headers arrive the
 * body streams for as long as the browser stays (SSE answers stream for up to a minute).
 */
export async function fetchWithDeadline(url: string, init: RequestInit, ms = UPSTREAM_TIMEOUT_MS): Promise<Response> {
  const controller = new AbortController();
  const outer = init.signal;
  const abort = () => controller.abort(outer?.reason);
  if (outer?.aborted) abort();
  outer?.addEventListener("abort", abort, { once: true });
  const timer = setTimeout(() => controller.abort(new DOMException("Upstream timed out", "TimeoutError")), ms);
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

export function isTimeout(err: unknown): boolean {
  return err instanceof DOMException && err.name === "TimeoutError";
}
