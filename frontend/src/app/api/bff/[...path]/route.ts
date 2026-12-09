import { type NextRequest, NextResponse } from "next/server";

import { accessToken, backendUrl } from "@/server/backend";

/** Largest request body forwarded: a 5 MB résumé plus multipart overhead. */
const MAX_BODY_BYTES = 6 * 1024 * 1024;

function tooLarge() {
  return NextResponse.json({ error: { code: "too_large", message: "The request is too large." } }, { status: 413 });
}

/**
 * Same-origin proxy for client components: /api/bff/<path> → Django /api/v1/<path>.
 * Attaches the bearer token server-side, streams responses (including SSE) straight through,
 * and rejects cross-site writes.
 */
async function proxy(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  const method = request.method.toUpperCase();

  if (method !== "GET" && method !== "HEAD") {
    const origin = request.headers.get("origin");
    if (!origin || new URL(origin).host !== request.headers.get("host")) {
      return NextResponse.json({ error: { code: "bad_origin", message: "Cross-site request blocked." } }, { status: 403 });
    }
  }

  const headers = new Headers();
  for (const name of ["content-type", "accept", "accept-language", "idempotency-key"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  headers.set("x-request-id", crypto.randomUUID());
  const token = await accessToken();
  if (token) headers.set("authorization", `Bearer ${token}`);

  // Request bodies are buffered: Django needs a Content-Length to parse multipart uploads, and a
  // cap here stops oversized bodies before they reach the API.
  let body: ArrayBuffer | undefined;
  if (method !== "GET" && method !== "HEAD") {
    if (Number(request.headers.get("content-length") ?? 0) > MAX_BODY_BYTES) return tooLarge();
    body = await request.arrayBuffer();
    if (body.byteLength > MAX_BODY_BYTES) return tooLarge();
  }

  const upstream = await fetch(`${backendUrl(`/${path.join("/")}`)}${request.nextUrl.search}`, {
    method,
    headers,
    body,
    cache: "no-store",
    signal: request.signal,
  });

  const responseHeaders = new Headers();
  for (const name of ["content-type", "cache-control", "x-request-id", "retry-after"]) {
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
