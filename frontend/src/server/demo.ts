import "server-only";

import { avatarSrc } from "@/content/avatars";
import demo from "@/content/demo/mentorship.json";
import type { PublicProfile } from "@/lib/types";

/**
 * Sample mentorship profiles, shown only when DEMO_DATA=1 and the API has no listed members
 * for that role (or cannot be reached). Every card built here carries `demo: true` and the
 * pages that show them add a banner saying they are samples, not real people.
 *
 * The same twelve profiles are in backend/apps/core/management/commands/demo_mentorship.json
 * for `python manage.py seed`, which stores them as real (clearly named demo_*) accounts.
 */
interface DemoEntry {
  key: string;
  role: "mentor" | "mentee";
  nickname: string;
  avatar: string;
  industry: string;
  city: string;
  province: string;
  years: number;
  languages: string[];
  topics: string[];
  capacity?: number;
  active?: number;
  occupation: { zh: string; en: string };
  headline: { zh: string; en: string };
  bio: { zh: string; en: string };
}

export function demoEnabled(): boolean {
  return process.env.DEMO_DATA === "1";
}

export interface DirectoryFilters {
  role: "mentor" | "mentee";
  topic?: string;
  language?: string;
  q?: string;
}

export function demoPeople(locale: string, f: DirectoryFilters): PublicProfile[] {
  const l = locale === "zh" ? "zh" : "en";
  const q = f.q?.trim().toLowerCase();
  return (demo as DemoEntry[])
    .map((d, i): PublicProfile => {
      const capacity = d.capacity ?? 1;
      const spots = Math.max(capacity - (d.active ?? 0), 0);
      return {
        id: `demo-${d.key}`,
        role: d.role,
        user: { id: -(i + 1), username: `demo_${d.key}`, display_name: d.nickname, avatar: avatarSrc(d.avatar), level: null },
        headline: d.headline[l],
        bio: d.bio[l],
        topics: d.topics,
        occupation: d.occupation[l],
        industry: d.industry,
        city: d.city,
        province: d.province,
        languages: d.languages,
        years_in_canada: d.years,
        is_open: d.role === "mentee" || spots > 0,
        spots_left: d.role === "mentor" ? spots : null,
        created_at: "2026-01-01T00:00:00Z",
        demo: true,
      };
    })
    .filter((p) => p.role === f.role)
    .filter((p) => !f.topic || p.topics.includes(f.topic))
    .filter((p) => !f.language || p.languages.includes(f.language))
    .filter(
      (p) =>
        !q ||
        [p.user.display_name, p.headline, p.bio, p.occupation].some((text) => text.toLowerCase().includes(q)),
    )
    .sort((a, b) => (a.role === "mentor" ? Number(b.is_open) - Number(a.is_open) : 0));
}

export function demoCounts(): { mentors: number; mentees: number } {
  const all = demo as DemoEntry[];
  return {
    mentors: all.filter((d) => d.role === "mentor").length,
    mentees: all.filter((d) => d.role === "mentee").length,
  };
}
