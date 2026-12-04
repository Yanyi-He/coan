/**
 * Anonymous device id for the community video feed. Shortloop uses it as the viewer key for
 * visitors who are not signed in, so its seen filter and recommendations work within a visit.
 *
 * Shared by the middleware (which issues it on the first visit to the feed), the server-side
 * feed render and the /api/media proxy. It must be scoped to "/" so the server-rendered first
 * page and the proxied requests that follow use the same id; edge-safe (no server-only imports).
 */
export const DEVICE_COOKIE = "coan_did";

const DEVICE_ID = /^[0-9a-f-]{36}$/;

export function isDeviceId(value: string | undefined): value is string {
  return Boolean(value && DEVICE_ID.test(value));
}

export function deviceCookieOptions() {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: 60 * 60 * 24 * 365,
  };
}

/** Feed pages whose first page is rendered on the server and needs the device id already. */
export const FEED_PAGE = /^\/(zh|en)\/media\/?$/;
