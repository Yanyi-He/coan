import "server-only";

import { TOPICS } from "@/lib/mentorship";
import type { MentorshipStats, Paginated, PublicProfile } from "@/lib/types";

import { backend } from "./backend";
import { type DirectoryFilters, demoCounts, demoEnabled, demoPeople } from "./demo";

export const DIRECTORY_PAGE_SIZE = 12;

export interface DirectoryPage {
  results: PublicProfile[];
  count: number;
  page: number;
  pages: number;
  /** True when the cards are samples (DEMO_DATA=1 and nobody is listed yet). */
  demo: boolean;
  /** API availability is independent of sample data and empty results. */
  unavailable: boolean;
  /** Listed members per role, for the tabs. */
  counts: { mentor: number; mentee: number };
}

export function parseRole(raw: string | undefined): "mentor" | "mentee" {
  return raw === "mentee" ? "mentee" : "mentor";
}

export function cleanFilters(role: "mentor" | "mentee", sp: { topic?: string; language?: string; q?: string }): DirectoryFilters {
  return {
    role,
    topic: sp.topic && (TOPICS as readonly string[]).includes(sp.topic) ? sp.topic : undefined,
    language: sp.language && ["zh", "en", "yue", "fr"].includes(sp.language) ? sp.language : undefined,
    q: sp.q?.trim().slice(0, 80) || undefined,
  };
}

/**
 * Loads one page of the public directory. Falls back to the sample profiles only when
 * DEMO_DATA=1 and the API reports nobody listed for that role (or is unreachable), so real
 * members always replace the samples as soon as the first one signs up.
 */
export async function loadDirectory(locale: string, f: DirectoryFilters, page = 1, pageSize = DIRECTORY_PAGE_SIZE): Promise<DirectoryPage> {
  const stats = await backend<MentorshipStats>("/mentorship/stats", { auth: false, revalidate: 60 }).catch(() => null);
  const demoOn = demoEnabled();
  const sample = demoCounts();
  const showSamples = (role: "mentor" | "mentee") =>
    demoOn && (!stats || (role === "mentor" ? stats.mentors : stats.mentees) === 0);
  const counts = {
    mentor: showSamples("mentor") ? sample.mentors : (stats?.mentors ?? 0),
    mentee: showSamples("mentee") ? sample.mentees : (stats?.mentees ?? 0),
  };

  if (!showSamples(f.role)) {
    const query = new URLSearchParams({ role: f.role, page: String(page), page_size: String(pageSize) });
    if (f.topic) query.set("topic", f.topic);
    if (f.language) query.set("language", f.language);
    if (f.q) query.set("q", f.q);
    const data = await backend<Paginated<PublicProfile>>(`/mentorship/people?${query}`, { auth: false, revalidate: 60 }).catch(
      () => null,
    );
    // Samples only stand in when the API is unreachable, never for an empty filter or page
    if (data || stats || !demoOn) {
      const count = data?.count ?? data?.results.length ?? 0;
      if (data && !stats) counts[f.role] = count;
      return { results: data?.results ?? [], count, page, pages: Math.max(1, Math.ceil(count / pageSize)), demo: false, unavailable: !data, counts };
    }
  }

  const all = demoPeople(locale, f);
  const pages = Math.max(1, Math.ceil(all.length / pageSize));
  const current = Math.min(page, pages);
  return {
    results: all.slice((current - 1) * pageSize, current * pageSize),
    count: all.length,
    page: current,
    pages,
    demo: true,
    unavailable: !stats,
    counts,
  };
}
