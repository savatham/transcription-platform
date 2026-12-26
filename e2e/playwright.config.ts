import { defineConfig, devices } from "@playwright/test";

const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";
const UI_URL = process.env.UI_URL ?? "http://127.0.0.1:3000";

export default defineConfig({
  testDir: "./tests",
  globalSetup: "./global-setup.ts",
  // One at a time: several browsers next to the whole app overload a small computer, and then
  // tests fail for no other reason.
  workers: 1,
  forbidOnly: !!process.env.CI,
  // No retries: a flaky test is fixed or deleted, never retried until green.
  retries: 0,
  // Password hashing is slow on purpose.
  expect: { timeout: 10_000 },
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    // API journeys need no browser.
    { name: "api", testMatch: /.*\.api\.spec\.ts/, use: { baseURL: API_URL } },
    // Browser journeys (a person using the UI). Added once the frontend exists.
    {
      name: "ui",
      testMatch: /.*\.ui\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], baseURL: UI_URL },
    },
  ],
});
