import "server-only";

import { randomBytes } from "node:crypto";
import { cookies } from "next/headers";

import { SESSION_COOKIE, SESSION_TTL_SECONDS } from "@/lib/constants";
import type { Me } from "@/lib/types";

import { redis } from "./redis";

/**
 * Server-side session (see docs/adr/0001-bff-session.md).
 * The browser only ever holds an opaque, HttpOnly session id; JWTs live in Redis.
 */
export interface Session {
  access: string;
  refresh: string;
  user: Me;
  createdAt: number;
  /** Delegated Shortloop token (see app/api/media), cached until shortly before expiry. */
  media?: { token: string; exp: number };
}

const key = (sid: string) => `bff:session:${sid}`;

export async function createSession(data: Omit<Session, "createdAt">): Promise<void> {
  const sid = randomBytes(32).toString("base64url");
  await redis.set(key(sid), JSON.stringify({ ...data, createdAt: Date.now() }), "EX", SESSION_TTL_SECONDS);
  const jar = await cookies();
  jar.set(SESSION_COOKIE, sid, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: SESSION_TTL_SECONDS,
  });
}

export async function readSessionId(): Promise<string | null> {
  const jar = await cookies();
  return jar.get(SESSION_COOKIE)?.value ?? null;
}

export async function getSession(): Promise<(Session & { sid: string }) | null> {
  const sid = await readSessionId();
  if (!sid) return null;
  let raw: string | null;
  try {
    raw = await redis.get(key(sid));
  } catch {
    // Redis unreachable: render the page as signed out rather than failing it
    return null;
  }
  return raw ? { ...(JSON.parse(raw) as Session), sid } : null;
}

export async function updateSession(sid: string, patch: Partial<Session>): Promise<void> {
  const raw = await redis.get(key(sid));
  if (!raw) return;
  await redis.set(key(sid), JSON.stringify({ ...JSON.parse(raw), ...patch }), "KEEPTTL");
}

export async function destroySession(): Promise<Session | null> {
  const sid = await readSessionId();
  const jar = await cookies();
  jar.delete(SESSION_COOKIE);
  if (!sid) return null;
  const raw = await redis.getdel(key(sid));
  return raw ? (JSON.parse(raw) as Session) : null;
}

/** Serialise refreshes per session so parallel requests don't burn the rotating refresh token twice. */
export async function withRefreshLock<T>(sid: string, fn: () => Promise<T>): Promise<T | null> {
  const lock = `bff:refresh-lock:${sid}`;
  for (let attempt = 0; attempt < 20; attempt++) {
    if (await redis.set(lock, "1", "PX", 5000, "NX")) {
      try {
        return await fn();
      } finally {
        await redis.del(lock);
      }
    }
    await new Promise((r) => setTimeout(r, 100));
  }
  return null;
}
