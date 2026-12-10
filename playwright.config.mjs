import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "tests/ui",
  testMatch: "*.spec.mjs",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: process.env.CI ? [["list"], ["github"]] : "list",
  globalSetup: "./tests/ui/global-setup.mjs",
  globalTeardown: "./tests/ui/global-teardown.mjs",
  use: {
    ...devices["Desktop Chrome"],
    viewport: { width: 1280, height: 900 },
    timezoneId: "America/New_York",
    locale: "en-US",
    trace: "retain-on-failure",
  },
});
