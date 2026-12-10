import { existsSync } from "node:fs";
import { join } from "node:path";

import type { Page } from "@playwright/test";

import { expect, settle, test } from "./fixtures";
import { MEMBER_STATE } from "./global-setup";
import { probeLayout } from "./layout-probe";
import { LOCALES, MEMBER_ROUTES, PUBLIC_ROUTES, url } from "./routes";

/**
 * Every route, both languages, five widths: no sideways scrolling, no covered controls, no crowded
 * small targets, no overlapping text. Each page loads once; the viewport is resized in place.
 * Set LAYOUT_SHOTS=<dir> to also save a full-page screenshot per width for a visual pass.
 */

const WIDTHS = (process.env.LAYOUT_WIDTHS ?? "390,768,1180,1280,1440").split(",").map(Number);
const SHOTS = process.env.LAYOUT_SHOTS;

async function scan(page: Page, path: string, label: string) {
  const response = await page.goto(path, { waitUntil: "domcontentloaded" });
  expect(response?.status(), `${path} responded`).toBeLessThan(400);
  await settle(page);
  await page.addStyleTag({ content: "html{scroll-behavior:auto!important} nextjs-portal{display:none!important}" });
  const problems: string[] = [];
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 });
    await page.waitForTimeout(150); // let resize observers and matchMedia listeners run
    for (const p of await page.evaluate(probeLayout, undefined)) problems.push(`[${width}] ${p}`);
    if (SHOTS) await page.screenshot({ path: join(SHOTS, `${label}-${width}.png`), fullPage: true });
  }
  return problems;
}

for (const locale of LOCALES) {
  test.describe(`layout ${locale}`, () => {
    for (const route of PUBLIC_ROUTES) {
      test(`/${locale}/${route}`, async ({ page }) => {
        const problems = await scan(page, url(locale, route), `${locale}-${route.replaceAll("/", "_") || "home"}`);
        expect(problems, problems.join("\n")).toEqual([]);
      });
    }
  });

  test.describe(`layout ${locale} (member)`, () => {
    test.skip(!existsSync(MEMBER_STATE), "no signed-in session (set E2E_USERNAME and E2E_PASSWORD)");
    test.use({ storageState: existsSync(MEMBER_STATE) ? MEMBER_STATE : undefined });
    for (const route of MEMBER_ROUTES) {
      test(`/${locale}/${route}`, async ({ page }) => {
        const problems = await scan(page, url(locale, route), `${locale}-m-${route.replaceAll("/", "_")}`);
        expect(problems, problems.join("\n")).toEqual([]);
      });
    }

    // Open menus are checked too: the account menu on wide screens, the menu sheet on narrow ones.
    test(`/${locale} header menus open`, async ({ page }) => {
      await page.goto(url(locale, "account"), { waitUntil: "domcontentloaded" });
      await settle(page);
      const problems: string[] = [];
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.click(".site-header .user-menu > button");
      for (const p of await page.evaluate(probeLayout, ".user-menu__panel")) problems.push(`[1440 account menu] ${p}`);
      await page.keyboard.press("Escape");
      for (const width of [390, 1280]) {
        await page.setViewportSize({ width, height: 900 });
        await page.click(".site-header .nav-toggle");
        for (const p of await page.evaluate(probeLayout, "dialog.menu-sheet")) problems.push(`[${width} menu sheet] ${p}`);
        await page.keyboard.press("Escape");
      }
      expect(problems, problems.join("\n")).toEqual([]);
    });
  });
}
