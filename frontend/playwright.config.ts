import { defineConfig, devices } from "@playwright/test";

// End-to-end tests run against a full local stack (`docker compose up` plus
// `npm run dev`, or the production rehearsal). They never start a server.
const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:3000";

export default defineConfig({
  testDir: "./e2e",
  outputDir: process.env.E2E_OUTPUT_DIR ?? "test-results",
  timeout: 90_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: process.env.CI ? 2 : 4,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  globalSetup: "./e2e/global-setup.ts",
  use: {
    baseURL,
    trace: "retain-on-failure",
    // Skips the home intro and keeps measurements stable; components honour it.
    reducedMotion: "reduce",
    locale: "en-CA",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
