import { cookies } from "next/headers";
import { type NextRequest, NextResponse } from "next/server";

import { DEVICE_COOKIE, mediaToken, SHORTLOOP_API_URL } from "@/server/media";

/**
 * Same-origin proxy to Shortloop, the short-video platform (a separate service).
 *
 * COAN is the identity provider: for signed-in members this route exchanges the session's
 * COAN access token for a short-lived token scoped to Shortloop (POST /api/v1/media/token),
 * caches it in the server-side session, and attaches it here. The browser never sees either
 * token. Anonymous viewers get a random device id cookie so recommendations can still
 * avoid repeats and learn within a visit.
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
  const jar = await cookies();
  let device = jar.get(DEVICE_COOKIE)?.value;
  const newDevice = !device || !/^[0-9a-f-]{36}$/.test(device);
  if (newDevice) device = crypto.randomUUID();

  const headers = new Headers();
  for (const name of ["content-type", "accept", "idempotency-key"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  headers.set("x-request-id", crypto.randomUUID());
  headers.set("x-device-id", device!);
  const forwarded = request.headers.get("x-forwarded-for")?.split(",")[0]?.trim();
  if (forwarded) headers.set("x-forwarded-for", forwarded);
  const token = await mediaToken().catch(() => null);
  if (token) headers.set("authorization", `Bearer ${token}`);

  let upstream: Response;
  try {
    upstream = await fetch(`${SHORTLOOP_API_URL}/v1/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`, {
      method, headers,
      body: method === "GET" || method === "HEAD" ? undefined : await request.arrayBuffer(),
      cache: "no-store", signal: request.signal,
    });
  } catch {
    return NextResponse.json({ error: { code: "media_unavailable", message: "Community videos are not available right now." } }, { status: 503 });
  }
  const responseHeaders = new Headers();
  for (const name of ["content-type", "cache-control", "x-request-id", "retry-after"]) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  const response = new NextResponse(upstream.status === 204 ? null : upstream.body, { status: upstream.status, headers: responseHeaders });
  if (newDevice) {
    response.cookies.set(DEVICE_COOKIE, device!, { httpOnly: true, sameSite: "lax", secure: process.env.NODE_ENV === "production", path: "/api/media", maxAge: 60 * 60 * 24 * 365 });
  }
  return response;
}

export { proxy as DELETE, proxy as GET, proxy as POST, proxy as PUT };
export const dynamic = "force-dynamic";
