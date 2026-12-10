import { appendFileSync, existsSync, readFileSync } from "node:fs";

import type { Page } from "@playwright/test";

import { expect, settle, test } from "./fixtures";
import { MEMBER_STATE } from "./global-setup";
import { probePurity } from "./purity-probe";
import { LOCALES, type Locale, MEMBER_ROUTES, PUBLIC_ROUTES, url } from "./routes";

/**
 * One language per interface (docs/DESIGN.md §3): every route in both languages, plus detail pages
 * found from the list pages in that language, since member content differs between them.
 */

/** PURITY_REPORT=<file> collects every problem in one list (handy for a first pass over many pages). */
const REPORT = process.env.PURITY_REPORT;
const { phrases, words } = JSON.parse(readFileSync("scripts/locale-allowlist.json", "utf8")) as { phrases: string[]; words: string[] };

/** Index pages and the detail links to follow from them, up to three of each. */
const DETAILS: Array<{ index: string; pattern: RegExp }> = [
  { index: "forum", pattern: /\/forum\/p\/\d+$/ },
  { index: "forum", pattern: /\/forum\/c\/[\w-]+$/ },
  { index: "events", pattern: /\/events\/(?!new$)[\w-]+$/ },
  { index: "stories", pattern: /\/stories\/[\w-]+$/ },
  { index: "shop", pattern: /\/shop\/(?!donate$)[\w-]+$/ },
  { index: "language/weekly", pattern: /\/language\/weekly\/[\w-]+$/ },
  { index: "mentorship/people", pattern: /\/u\/[\w.-]+$/ },
  { index: "forum", pattern: /\/u\/[\w.-]+$/ },
];

async function check(page: Page, locale: Locale, path: string) {
  const response = await page.goto(path, { waitUntil: "domcontentloaded" });
  expect(response?.status(), `${path} responded`).toBeLessThan(400);
  await settle(page);
  // Menus and disclosure widgets render their content only when open: open them first
  await page.evaluate(() => document.querySelectorAll("details").forEach((d) => d.setAttribute("open", "")));
  const problems = await page.evaluate(probePurity, { locale, phrases, words });
  if (REPORT && problems.length) appendFileSync(REPORT, `## ${path}\n${problems.join("\n")}\n\n`);
  expect(problems, `${path}\n${problems.join("\n")}`).toEqual([]);
}

for (const locale of LOCALES) {
  test.describe(`locale purity ${locale}`, () => {
    for (const route of PUBLIC_ROUTES) {
      test(`/${locale}/${route}`, async ({ page }) => check(page, locale, url(locale, route)));
    }

    test(`/${locale} detail pages`, async ({ page }) => {
      test.setTimeout(240_000);
      const paths = new Set<string>();
      for (const index of new Set(DETAILS.map((d) => d.index))) {
        await page.goto(url(locale, index), { waitUntil: "domcontentloaded" });
        const hrefs = await page.$$eval("a[href]", (as) => as.map((a) => new URL((a as HTMLAnchorElement).href).pathname));
        for (const { pattern } of DETAILS.filter((d) => d.index === index)) {
          for (const href of [...new Set(hrefs.filter((h) => h.startsWith(`/${locale}/`) && pattern.test(h)))].slice(0, 3)) {
            paths.add(href);
          }
        }
      }
      expect(paths.size, "found detail pages to check").toBeGreaterThan(3);
      for (const path of paths) await check(page, locale, path);
    });
  });

  test.describe(`locale purity ${locale} (member)`, () => {
    test.skip(!existsSync(MEMBER_STATE), "no signed-in session (set E2E_USERNAME and E2E_PASSWORD)");
    test.use({ storageState: existsSync(MEMBER_STATE) ? MEMBER_STATE : undefined });
    for (const route of MEMBER_ROUTES) {
      test(`/${locale}/${route}`, async ({ page }) => check(page, locale, url(locale, route)));
    }
  });
}
