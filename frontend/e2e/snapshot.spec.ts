import { test, open } from "./fixtures";
import { MEMBER_STATE } from "./global-setup";
import { LOCALES, MEMBER_ROUTES, PUBLIC_ROUTES, url } from "./routes";

/**
 * Full-page screenshots of every route, for before/after design review. Runs only when SNAPSHOT_DIR
 * is set: `SNAPSHOT_DIR=/tmp/shots npx playwright test snapshot`.
 */
const dir = process.env.SNAPSHOT_DIR;
const widths = (process.env.SNAPSHOT_WIDTHS ?? "390,1440").split(",").map(Number);

test.skip(!dir, "set SNAPSHOT_DIR to take screenshots");

for (const locale of LOCALES) {
  for (const width of widths) {
    for (const route of PUBLIC_ROUTES) {
      test(`${locale} ${width} /${route}`, async ({ page }) => {
        await page.setViewportSize({ width, height: 900 });
        await open(page, url(locale, route));
        await page.screenshot({ path: `${dir}/${locale}-${width}-${route.replaceAll("/", "_") || "home"}.png`, fullPage: true });
      });
    }
  }
}

test.describe("member pages", () => {
  test.skip(!process.env.E2E_USERNAME, "set E2E_USERNAME and E2E_PASSWORD");
  test.use({ storageState: MEMBER_STATE });
  for (const locale of LOCALES) {
    for (const width of widths) {
      for (const route of MEMBER_ROUTES) {
        test(`${locale} ${width} /${route}`, async ({ page }) => {
          await page.setViewportSize({ width, height: 900 });
          await open(page, url(locale, route));
          await page.screenshot({ path: `${dir}/${locale}-${width}-${route.replaceAll("/", "_")}.png`, fullPage: true });
        });
      }
    }
  }
});
