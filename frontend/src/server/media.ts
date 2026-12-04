import "server-only";

import { cookies } from "next/headers";

import { DEVICE_COOKIE, isDeviceId } from "@/lib/device";

import { accessToken, backendUrl } from "./backend";
import { getSession, updateSession } from "./session";

/**
 * Server-side access to Shortloop, the short-video platform. COAN is its identity provider:
 * a member's session is exchanged for a short-lived, audience-scoped token (POST
 * /api/v1/media/token), cached in the Redis session and never sent to the browser.
 */
export const SHORTLOOP_API_URL = process.env.SHORTLOOP_API_URL ?? "http://localhost:18080";
export { DEVICE_COOKIE };

export async function mediaToken(): Promise<string | null> {
  const session = await getSession();
  if (!session) return null;
  if (session.media && session.media.exp > Date.now() + 60_000) return session.media.token;
  const access = await accessToken();
  if (!access) return null;
  const res = await fetch(backendUrl("/media/token"), { method: "POST", headers: { Authorization: `Bearer ${access}` }, cache: "no-store" });
  if (!res.ok) return null;
  const data = (await res.json()) as { token: string; expires_in: number };
  await updateSession(session.sid, { media: { token: data.token, exp: Date.now() + data.expires_in * 1000 } });
  return data.token;
}

export async function deviceId(): Promise<string | undefined> {
  const value = (await cookies()).get(DEVICE_COOKIE)?.value;
  return isDeviceId(value) ? value : undefined;
}

/** GET from Shortloop during server rendering; null when the service is unreachable. */
export async function shortloopGet<T>(path: string): Promise<T | null> {
  const headers: Record<string, string> = { accept: "application/json" };
  const [token, device] = await Promise.all([mediaToken().catch(() => null), deviceId()]);
  if (token) headers.authorization = `Bearer ${token}`;
  if (device) headers["x-device-id"] = device;
  try {
    const res = await fetch(`${SHORTLOOP_API_URL}/v1${path}`, { headers, cache: "no-store", signal: AbortSignal.timeout(1500) });
    return res.ok ? ((await res.json()) as T) : null;
  } catch {
    return null;
  }
}
