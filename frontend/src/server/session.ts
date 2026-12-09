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

/** Delete a session whose tokens are no longer valid (the cookie is cleared on the next sign-in or sign-out). */
export async function dropSession(sid: string): Promise<void> {
  await redis.del(key(sid)).catch(() => undefined);
}

/**
 * Lock lifetime. The refresh request it guards times out sooner (REFRESH_TIMEOUT_MS), so a holder
 * cannot outlive its lock and let a second refresh spend the rotating refresh token in parallel.
 */
export const REFRESH_LOCK_MS = 8_000;

/** Delete the lock only if this holder still owns it: an expired holder must not free the next one's lock. */
const RELEASE = `if redis.call("get", KEYS[1]) == ARGV[1] then return redis.call("del", KEYS[1]) else return 0 end`;

/** Serialise refreshes per session so parallel requests don't burn the rotating refresh token twice. */
export async function withRefreshLock<T>(sid: string, fn: () => Promise<T>): Promise<T | null> {
  const lock = `bff:refresh-lock:${sid}`;
  const owner = randomBytes(16).toString("base64url");
  const deadline = Date.now() + REFRESH_LOCK_MS + 1_000;
  while (Date.now() < deadline) {
    if (await redis.set(lock, owner, "PX", REFRESH_LOCK_MS, "NX")) {
      try {
        return await fn();
      } finally {
        await redis.eval(RELEASE, 1, lock, owner).catch(() => undefined);
      }
    }
    await new Promise((r) => setTimeout(r, 100));
  }
  return null;
}
