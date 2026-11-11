import { NextResponse } from "next/server";

import { backend } from "@/server/backend";
import { getSession, updateSession } from "@/server/session";

/**
 * Who is signed in? Answered from the Redis session so the header can hydrate
 * without making every page dynamic. `?fresh=1` re-reads the profile from Django
 * (e.g. after earning points).
 */
export async function GET(request: Request) {
  const session = await getSession();
  if (!session) return NextResponse.json({ user: null }, { headers: { "cache-control": "no-store" } });
  let user = session.user;
  if (new URL(request.url).searchParams.get("fresh") === "1") {
    try {
      user = await backend("/me");
      await updateSession(session.sid, { user });
    } catch {
      // keep the cached profile if Django is momentarily unavailable
    }
  }
  return NextResponse.json({ user }, { headers: { "cache-control": "no-store" } });
}

export const dynamic = "force-dynamic";
