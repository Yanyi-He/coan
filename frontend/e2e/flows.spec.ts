import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";

import { expect, open, test } from "./fixtures";

/**
 * End-to-end flows against the local stack (frontend, backend, worker, Mailpit). The header must
 * reflect sign-in and sign-out at once, without waiting for the session cache to expire.
 */

const MAILPIT = process.env.E2E_MAILPIT_URL ?? "http://localhost:8025";
const SERVICE_SLUGS = ["resume-review", "interview-practice", "language-partner", "coding-partner"];
const RETIRED_SLUGS = ["presto-25", "grocery-50", "rom-pass", "coan-tote", "coan-toque", "tax-clinic"];

// Wide enough for the full header; at 1280px and below the account menu moves into the menu sheet.
test.use({ viewport: { width: 1440, height: 900 } });

const signedInHeader = ".site-header .user-menu";
const loginLink = ".site-header a.header-link[href*='/login']";

/** The newest verification link Mailpit received for this address (the worker sends it shortly after sign-up). */
async function verificationLink(email: string): Promise<string> {
  const deadline = Date.now() + 30_000;
  while (Date.now() < deadline) {
    const search = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:"${email}"`)}`);
    const { messages } = (await search.json()) as { messages: { ID: string }[] };
    if (messages.length) {
      const message = (await (await fetch(`${MAILPIT}/api/v1/message/${messages[0]!.ID}`)).json()) as { Text: string };
      const match = message.Text.match(/https?:\/\/\S+\/verify-email\?token=[^\s>"]+/);
      if (match) return match[0];
    }
    await new Promise((r) => setTimeout(r, 1000));
  }
  throw new Error(`no verification email for ${email}`);
}

test("sign-up shows the member in the header at once, and the emailed link verifies them", async ({ page }) => {
  const id = randomBytes(4).toString("hex");
  const email = `e2e-${id}@example.test`;
  await open(page, "/en/register");
  await page.fill("input[name=email]", email);
  await page.fill("input[name=username]", `e2e_${id}`);
  await page.fill("input[name=password]", `pw-${randomBytes(8).toString("hex")}`);
  await page.check("input[name=accept_terms]");
  await Promise.all([page.waitForURL(/\/account\?welcome=1/), page.click("form button[type=submit]")]);
  await expect(page.locator(signedInHeader)).toBeVisible();
  await expect(page.locator(loginLink)).toHaveCount(0);

  const link = new URL(await verificationLink(email));
  await open(page, link.pathname + link.search);
  await expect(page.locator("main h1")).toHaveText(/Email confirmed/);
  await expect(page.locator(signedInHeader)).toBeVisible();
});

test("a member can download their data and close their account", async ({ page }) => {
  const id = randomBytes(4).toString("hex");
  const email = `e2e-${id}@example.test`;
  const password = `pw-${randomBytes(8).toString("hex")}`;
  await open(page, "/en/register");
  await page.fill("input[name=email]", email);
  await page.fill("input[name=username]", `e2e_${id}`);
  await page.fill("input[name=password]", password);
  await page.check("input[name=accept_terms]");
  await Promise.all([page.waitForURL(/\/account\?welcome=1/), page.click("form button[type=submit]")]);

  await open(page, "/en/account/settings");
  const [download] = await Promise.all([page.waitForEvent("download"), page.click("a[href='/api/bff/me/export']")]);
  expect(download.suggestedFilename()).toMatch(/^coan-account-\d{4}-\d{2}-\d{2}\.json$/);
  const exported = JSON.parse(readFileSync((await download.path())!, "utf8")) as { account: { email: string } };
  expect(exported.account.email).toBe(email);

  const close = page.locator("form.close-account");
  await close.locator("button[type=submit]").click();
  await expect(close.locator(".c-error")).toHaveCount(2); // password and confirmation are both required
  await close.locator("input[name=password]").fill(password);
  await close.locator("input[name=confirm]").check();
  await Promise.all([page.waitForURL(/\/en\/goodbye$/), close.locator("button[type=submit]").click()]);
  await expect(page.locator("main h1")).toHaveText("Your account is closed");
  await expect(page.locator(loginLink)).toBeVisible();

  await open(page, "/en/login");
  await page.fill("input[name=username]", `e2e_${id}`);
  await page.fill("input[name=password]", password);
  await page.click("form button[type=submit]");
  await expect(page.locator("form [role=alert]").first()).toBeVisible();
  await expect(page).toHaveURL(/\/en\/login/);
});

test("sign-in and sign-out update the header at once", async ({ page }) => {
  const username = process.env.E2E_USERNAME;
  const password = process.env.E2E_PASSWORD;
  test.skip(!username || !password, "set E2E_USERNAME and E2E_PASSWORD");
  await open(page, "/en/login");
  await page.fill("input[name=username]", username!);
  await page.fill("input[name=password]", password!);
  await Promise.all([page.waitForURL((u) => !u.pathname.endsWith("/login")), page.click("form button[type=submit]")]);
  await expect(page.locator(signedInHeader)).toBeVisible();

  await page.click(`${signedInHeader} > button`);
  await Promise.all([page.waitForURL((u) => /^\/(en|zh)\/?$/.test(u.pathname)), page.click(".user-menu__panel form button[type=submit]")]);
  await expect(page.locator(loginLink)).toBeVisible();
  await expect(page.locator(signedInHeader)).toHaveCount(0);
});

test("the shop lists only volunteer services and member donations", async ({ page }) => {
  await open(page, "/en/shop");
  const slugs = await page
    .locator(".product-card")
    .evaluateAll((cards) => cards.map((a) => (a.getAttribute("href") ?? "").split("/").pop() ?? ""));
  expect(slugs.length).toBeGreaterThan(0);
  for (const slug of slugs) expect(RETIRED_SLUGS).not.toContain(slug);
  for (const slug of SERVICE_SLUGS) expect(slugs).toContain(slug);
  await expect(page.locator(".c-tabs a")).toHaveCount(3); // All, Services, From members
});

test("a question asked before signing in is asked after signing in", async ({ page }) => {
  const username = process.env.E2E_USERNAME;
  const password = process.env.E2E_PASSWORD;
  test.skip(!username || !password, "set E2E_USERNAME and E2E_PASSWORD");
  const question = "How do I apply for a SIN?";
  await open(page, `/en/assistant/settlement?q=${encodeURIComponent(question)}`);
  await page.click(".composer-bar a[href*='/login']");
  await page.waitForURL(/\/login/);
  expect(page.url()).not.toContain("SIN"); // the question never travels in a URL
  await page.fill("input[name=username]", username!);
  await page.fill("input[name=password]", password!);
  await Promise.all([page.waitForURL(/\/assistant\/settlement$/), page.click("form button[type=submit]")]);
  await expect(page.locator(".chat-log")).toContainText(question);
});

test("English comes first, and choosing Chinese is remembered", async ({ page, context }) => {
  await context.setExtraHTTPHeaders({ "Accept-Language": "zh-CN,zh;q=0.9" }); // the browser's language is ignored
  await open(page, "/");
  await expect(page).toHaveURL(/\/en$/);
  await Promise.all([page.waitForURL(/\/zh$/), page.click(".site-header .lang-switch a[lang='zh-CN']")]);
  await open(page, "/");
  await expect(page).toHaveURL(/\/zh$/);
  await open(page, "/en/forum"); // opening a shared English link does not change the choice
  await open(page, "/");
  await expect(page).toHaveURL(/\/zh$/);
});

test("Chat now sends quick topics and typed questions to the right pages", async ({ page }) => {
  await open(page, "/en/events");
  await page.click(".concierge-fab");
  const panel = page.getByRole("dialog", { name: "COAN assistant" });
  await expect(panel).toBeVisible();
  await expect(panel.locator(".concierge-composer__input")).toBeFocused();

  // Escape closes the panel and gives focus back to the button
  await page.keyboard.press("Escape");
  await expect(panel).toBeHidden();
  await expect(page.locator(".concierge-fab")).toBeFocused();

  // A quick topic navigates without typing anything
  await page.click(".concierge-fab");
  await Promise.all([page.waitForURL(/\/en\/mentorship$/), panel.getByRole("link", { name: "Find a mentor" }).click()]);

  // A typed question is matched to pages, in either language
  await page.click(".concierge-fab");
  await panel.locator(".concierge-composer__input").fill("周末想去植树");
  await page.keyboard.press("Enter");
  await Promise.all([
    page.waitForURL(/\/en\/events\?category=volunteering$/),
    panel.locator(".concierge-routes").getByRole("link", { name: "Volunteer days" }).click(),
  ]);

  // With the model on, its words are shown with the pages it picked (the test server has no key, so the
  // reply is supplied here; the endpoint itself is covered by apps/agent/tests/test_concierge.py)
  await page.route("**/api/bff/agent/concierge", (route) =>
    route.fulfill({
      json: { mode: "model", reply: "A mentor can help you plan your first months.", routes: ["mentor"], handoff_settlement: false },
    }),
  );
  await page.click(".concierge-fab");
  await panel.locator(".concierge-composer__input").fill("I don't know where to begin");
  await page.keyboard.press("Enter");
  await expect(panel.getByText("A mentor can help you plan your first months.")).toBeVisible();
  await expect(panel.locator(".concierge-turn").last().getByRole("link", { name: "Find a mentor" })).toBeVisible();
  await page.unroute("**/api/bff/agent/concierge");

  // An open question is handed to the settlement advisor through sessionStorage, not the URL
  await page.click(".concierge-fab");
  await panel.locator(".concierge-composer__input").fill("How do I get a health card?");
  await page.keyboard.press("Enter");
  await Promise.all([page.waitForURL(/\/en\/assistant\/settlement$/), panel.locator(".concierge-handoff").last().click()]);
  expect(await page.evaluate(() => sessionStorage.getItem("coan:pending-question"))).toBe("How do I get a health card?");
  await expect(page.locator(".concierge-fab")).toHaveCount(0); // the advisor page has its own chat
});
