import { test as base, expect, type Page } from "@playwright/test";

/**
 * Every test looks like a different visitor. The BFF forwards X-Real-IP when TRUST_PROXY_HEADERS=1
 * (as Caddy does in production), so anonymous rate limits are counted per test, not for the whole run.
 */
export const test = base.extend({
  extraHTTPHeaders: async ({}, use) => {
    const octet = () => 1 + Math.floor(Math.random() * 250);
    await use({ "X-Real-IP": `10.${octet()}.${octet()}.${octet()}` });
  },
  // The Chat now nudge appears once per session after a few seconds; mark it seen so it never lands
  // on top of a page mid-measurement.
  page: async ({ page }, use) => {
    await page.addInitScript(() => {
      try {
        sessionStorage.setItem("coan:concierge-nudge", "1");
      } catch {
        /* ignore */
      }
    });
    await use(page);
  },
});

export { expect };

/** Freeze motion and move the pointer out of the way so measurements and screenshots are stable. */
export async function settle(page: Page) {
  await page.addStyleTag({
    content: "*,*::before,*::after{animation:none!important;transition:none!important;caret-color:transparent!important}",
  });
  await page.mouse.move(1, 1);
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  await page.waitForLoadState("load");
}

/** Open a page and wait until it is usable. */
export async function open(page: Page, path: string) {
  const response = await page.goto(path, { waitUntil: "domcontentloaded" });
  await settle(page);
  return response;
}
