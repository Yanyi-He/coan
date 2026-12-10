import { chromium, type FullConfig } from "@playwright/test";
import { mkdir } from "node:fs/promises";

import { LOCALES, MEMBER_ROUTES, PUBLIC_ROUTES, url } from "./routes";

export const MEMBER_STATE = "e2e/.auth/member.json";

/**
 * 1. Requests every route once, one at a time. `next dev` compiles routes on first request, and
 *    parallel first requests can corrupt .next/prerender-manifest.json; after this every route is built.
 * 2. Signs the E2E member in and saves the session for tests that need it.
 */
export default async function globalSetup(config: FullConfig) {
  const baseURL = config.projects[0]?.use.baseURL ?? "http://localhost:3000";
  for (const locale of LOCALES) {
    for (const route of [...PUBLIC_ROUTES, ...MEMBER_ROUTES]) {
      await fetch(new URL(url(locale, route), baseURL), { redirect: "manual" }).catch(() => undefined);
    }
  }

  const username = process.env.E2E_USERNAME;
  const password = process.env.E2E_PASSWORD;
  if (!username || !password) return;
  const browser = await chromium.launch();
  const page = await browser.newPage({ baseURL });
  await page.goto("/en/login");
  await page.fill("input[name=username]", username);
  await page.fill("input[name=password]", password);
  await Promise.all([page.waitForURL((u) => !u.pathname.endsWith("/login")), page.click("form button[type=submit]")]);
  await mkdir("e2e/.auth", { recursive: true });
  await page.context().storageState({ path: MEMBER_STATE });
  await browser.close();
}
