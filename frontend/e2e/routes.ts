import type { Page } from "@playwright/test";

export const LOCALES = ["en", "zh"] as const;
export type Locale = (typeof LOCALES)[number];

/** Pages anyone can open. Paths are locale-relative ("" is the home page). */
export const PUBLIC_ROUTES = [
  "",
  "about",
  "contact",
  "credits",
  "donate",
  "employment",
  "employment/jobs",
  "events",
  "forum",
  "language",
  "language/weekly",
  "language/words",
  "mentorship",
  "mentorship/people",
  "shop",
  "stories",
  "volunteer",
  "assistant",
  "assistant/career",
  "assistant/how-it-works",
  "assistant/language",
  "assistant/settlement",
  "login",
  "register",
  "forgot-password",
  "privacy",
  "terms",
  "accessibility",
  "goodbye",
] as const;

/** Pages that need a signed-in member (the crawl uses the E2E account when one is configured). */
export const MEMBER_ROUTES = [
  "account",
  "account/events",
  "account/orders",
  "account/settings",
  "messages",
  "notifications",
  "mentorship/apply",
  "mentorship/matches",
  "events/new",
  "forum/submit",
  "shop/donate",
] as const;

/** Index pages whose first matching link gives one detail page of each kind. */
const DETAIL_SOURCES: Array<{ index: string; pattern: RegExp }> = [
  { index: "forum", pattern: /\/forum\/p\/\d+$/ },
  { index: "forum", pattern: /\/forum\/c\/[\w-]+$/ },
  { index: "events", pattern: /\/events\/(?!new$)[\w-]+$/ },
  { index: "stories", pattern: /\/stories\/[\w-]+$/ },
  { index: "shop", pattern: /\/shop\/(?!donate$)[\w-]+$/ },
  { index: "language/weekly", pattern: /\/language\/weekly\/[\w-]+$/ },
  { index: "mentorship/people", pattern: /\/u\/[\w.-]+$/ },
];

/** Find one detail page per kind by reading links from the index pages. */
export async function discoverDetailRoutes(page: Page, locale: Locale = "en"): Promise<string[]> {
  const found = new Set<string>();
  const byIndex = new Map<string, string[]>();
  for (const { index } of DETAIL_SOURCES) {
    if (byIndex.has(index)) continue;
    await page.goto(`/${locale}/${index}`);
    const hrefs = await page.$$eval("a[href]", (as) => as.map((a) => new URL((a as HTMLAnchorElement).href).pathname));
    byIndex.set(index, hrefs);
  }
  for (const { index, pattern } of DETAIL_SOURCES) {
    const hit = byIndex.get(index)?.find((href) => pattern.test(href));
    if (hit) found.add(hit.replace(/^\/(en|zh)\//, ""));
  }
  return [...found];
}

export const url = (locale: Locale, route: string) => `/${locale}${route ? `/${route}` : ""}`;
