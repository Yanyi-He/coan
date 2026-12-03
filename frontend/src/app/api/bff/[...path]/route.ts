import { type NextRequest, NextResponse } from "next/server";

import { accessToken, backendUrl } from "@/server/backend";

/**
 * Same-origin proxy for client components: /api/bff/<path> → Django /api/v1/<path>.
 * Attaches the bearer token server-side, streams responses (including SSE) straight through,
 * and rejects cross-site writes.
 */
async function proxy(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  const { path } = await params;
  const method = request.method.toUpperCase();
  const mediaPlayback = path[0] === "media" && path[1] === "playback";

  // Worker credentials and control endpoints are never reachable through the browser BFF.
  if (path[0] === "media" && path[1] === "internal") {
    return NextResponse.json({ error: { code: "not_found", message: "Not found." } }, { status: 404 });
  }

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

  const upstream = await fetch(`${backendUrl(`/${path.join("/")}`)}${request.nextUrl.search}`, {
    method,
    headers,
    body: method === "GET" || method === "HEAD" ? undefined : request.body,
    // Required by Node's fetch when forwarding a ReadableStream body.
    ...(method === "GET" || method === "HEAD" ? {} : { duplex: "half" }),
    cache: "no-store",
    ...(mediaPlayback ? { redirect: "manual" as const } : {}),
    signal: request.signal,
  } as RequestInit);

  const responseHeaders = new Headers();
  if (mediaPlayback && upstream.headers.get("location")) {
    responseHeaders.set("location", upstream.headers.get("location")!);
  }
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
