import "server-only";

import { headers as nextHeaders } from "next/headers";
import { unstable_rethrow } from "next/navigation";
import { getLocale } from "next-intl/server";

import { ApiError, type ErrorBody } from "@/lib/errors";

import { dropSession, getSession, updateSession, withRefreshLock, type Session } from "./session";
import { REFRESH_TIMEOUT_MS, forwardedHeaders } from "./upstream";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

export interface BackendInit {
  method?: string;
  body?: unknown;
  /** Attach the member's access token when a session exists (default true). */
  auth?: boolean;
  /** Next.js data cache revalidation in seconds (public GETs only). */
  revalidate?: number;
  headers?: Record<string, string>;
}

/** Decode the JWT `exp` without verifying (verification happens in Django). */
function expiresSoon(token: string): boolean {
  try {
    const payload = JSON.parse(Buffer.from(token.split(".")[1] ?? "", "base64url").toString());
    return typeof payload.exp === "number" && payload.exp * 1000 < Date.now() + 30_000;
  } catch {
    return true;
  }
}

async function refreshAccess(session: Session & { sid: string }): Promise<string | null> {
  return withRefreshLock(session.sid, async () => {
    // Another request may have refreshed while this one waited for the lock; its tokens are the live ones.
    const current = (await getSession()) ?? session;
    if (!expiresSoon(current.access)) return current.access;
    let res: Response;
    try {
      res = await fetch(`${BACKEND_URL}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh: current.refresh }),
        cache: "no-store",
        signal: AbortSignal.timeout(REFRESH_TIMEOUT_MS),
      });
    } catch {
      return null; // Django unreachable: this request goes out signed out; the session stays for the next
    }
    if (res.status === 400 || res.status === 401) {
      await dropSession(session.sid); // the refresh token expired or was revoked: sign out everywhere
      return null;
    }
    if (!res.ok) return null;
    const data = (await res.json()) as { access: string; refresh?: string };
    await updateSession(session.sid, { access: data.access, refresh: data.refresh ?? current.refresh });
    return data.access;
  });
}

/** Resolve the bearer token for the current request, refreshing it if it is about to expire. */
export async function accessToken(): Promise<string | null> {
  const session = await getSession();
  if (!session) return null;
  return expiresSoon(session.access) ? refreshAccess(session) : session.access;
}

async function incomingHeaders(): Promise<Headers> {
  try {
    return new Headers(await nextHeaders());
  } catch (err) {
    unstable_rethrow(err); // Next.js signals dynamic rendering by throwing; let those through
    return new Headers(); // outside a request: scripts and build-time data
  }
}

export function backendUrl(path: string): string {
  return `${BACKEND_URL}/api/v1${path}`;
}

/** Server-side call to the Django API. Throws ApiError with the uniform error envelope. */
export async function backend<T>(path: string, init: BackendInit = {}): Promise<T> {
  const lang = await getLocale().catch(() => "zh");
  // A cacheable call (revalidate) must not read the request headers: that would make the page dynamic.
  // Its result is shared by every visitor anyway, so there is no visitor address to forward. It also
  // sends no request ID: Next.js keys its fetch cache on the request headers, and a fresh random ID
  // on every call would mean the cache never hits.
  const cacheable = init.revalidate !== undefined;
  const forwarded = cacheable ? new Headers() : forwardedHeaders(await incomingHeaders());
  const headers: Record<string, string> = {
    ...Object.fromEntries(forwarded),
    "Accept-Language": lang,
    ...init.headers,
  };
  const isForm = typeof FormData !== "undefined" && init.body instanceof FormData;
  if (init.body !== undefined && !isForm) headers["Content-Type"] = "application/json";

  const token = init.auth === false ? null : await accessToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(backendUrl(path), {
    method: init.method ?? "GET",
    headers,
    body: init.body === undefined ? undefined : isForm ? (init.body as FormData) : JSON.stringify(init.body),
    ...(init.revalidate !== undefined && !token
      ? { next: { revalidate: init.revalidate } }
      : { cache: "no-store" as const }),
  });

  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, (data as { error?: ErrorBody }).error);
  return data as T;
}

/** Like `backend`, but returns null instead of throwing on 404 (for optional page data). */
export async function backendOrNull<T>(path: string, init?: BackendInit): Promise<T | null> {
  try {
    return await backend<T>(path, init);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}
