import { type NextRequest, NextResponse } from "next/server";

import { accessToken, backendUrl } from "@/server/backend";
import { MAX_BODY_BYTES, fetchWithDeadline, forwardedHeaders, isTimeout, readCapped } from "@/server/upstream";

function error(status: number, code: string, message: string) {
  return NextResponse.json({ error: { code, message } }, { status });
}

const tooLarge = () => error(413, "too_large", "The request is too large.");

/**
 * Same-origin proxy for client components: /api/bff/<path> → Django /api/v1/<path>.
 * Attaches the bearer token server-side, forwards the visitor's address only from the trusted proxy
 * (server/upstream.ts), caps request bodies while reading them, streams responses (including SSE)
 * straight through, and rejects cross-site writes.
 */
async function proxy(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  const method = request.method.toUpperCase();
  const writes = method !== "GET" && method !== "HEAD";

  if (writes) {
    const origin = request.headers.get("origin");
    if (!origin || new URL(origin).host !== request.headers.get("host")) {
      return error(403, "bad_origin", "Cross-site request blocked.");
    }
  }

  const headers = forwardedHeaders(request.headers);
  for (const name of ["content-type", "accept", "accept-language", "idempotency-key", "last-event-id"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const token = await accessToken();
  if (token) headers.set("authorization", `Bearer ${token}`);

  // Request bodies are buffered: Django needs a Content-Length to parse multipart uploads. The cap is
  // enforced while reading, so a chunked body without Content-Length cannot fill the server's memory.
  let body: ArrayBuffer | undefined;
  if (writes) {
    const declared = Number(request.headers.get("content-length") ?? 0);
    if (declared > MAX_BODY_BYTES) return tooLarge();
    const read = await readCapped(request.body);
    if (read === null) return tooLarge();
    body = read;
  }

  let upstream: Response;
  try {
    upstream = await fetchWithDeadline(`${backendUrl(`/${path.join("/")}`)}${request.nextUrl.search}`, {
      method,
      headers,
      body,
      cache: "no-store",
      signal: request.signal,
    });
  } catch (err) {
    if (request.signal.aborted) return new Response(null, { status: 499 });
    return isTimeout(err)
      ? error(504, "upstream_timeout", "The service took too long to answer. Please try again.")
      : error(502, "upstream_unavailable", "The service is unavailable. Please try again shortly.");
  }

  const responseHeaders = new Headers();
  for (const name of ["content-type", "cache-control", "content-disposition", "x-request-id", "retry-after"]) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  if (upstream.headers.get("content-type")?.startsWith("text/event-stream")) {
    responseHeaders.set("x-accel-buffering", "no");
  }
  return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
}

export { proxy as DELETE, proxy as GET, proxy as PATCH, proxy as POST, proxy as PUT };
export const dynamic = "force-dynamic";
