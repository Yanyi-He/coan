import "server-only";

import Redis from "ioredis";

const globalForRedis = globalThis as unknown as { coanRedis?: Redis };

function connect(): Redis {
  const client = new Redis(process.env.REDIS_URL ?? "redis://localhost:6379/1", {
    // Fail a command quickly when Redis is down, so pages render as signed-out instead of hanging
    maxRetriesPerRequest: 1,
    connectTimeout: 3000,
    enableAutoPipelining: true,
  });
  // Without a listener ioredis reports every reconnect attempt as an unhandled error.
  // Warn at most once a minute; public pages keep working, sign-in needs Redis.
  let lastWarning = 0;
  client.on("error", (err: Error & { code?: string }) => {
    if (Date.now() - lastWarning < 60_000) return;
    lastWarning = Date.now();
    const reason = err.message || err.code || err.name;
    console.warn(`[redis] ${reason}: sessions are unavailable until Redis is reachable`);
  });
  return client;
}

/** One connection per server process (survives Next.js dev hot reloads). */
export const redis: Redis = globalForRedis.coanRedis ?? connect();

if (process.env.NODE_ENV !== "production") globalForRedis.coanRedis = redis;
