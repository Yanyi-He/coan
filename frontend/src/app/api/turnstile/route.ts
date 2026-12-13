import { NextResponse } from "next/server";

/**
 * The public Turnstile site key, read at request time. Pages are prerendered in CI without
 * environment variables, so the key cannot be baked into them. No key = checks are off (development).
 */
export const dynamic = "force-dynamic";

export function GET() {
  const siteKey = process.env.TURNSTILE_SITE_KEY?.trim() || null;
  return NextResponse.json({ siteKey }, { headers: { "cache-control": "public, max-age=300" } });
}
