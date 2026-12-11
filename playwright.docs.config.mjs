// The README's screenshots: `npm run screenshots` renders them from tools/preview/demo.json (python tools/demo.py).
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "tests/ui",
  testMatch: "*.shots.mjs",
  workers: 1,
  reporter: "list",
  use: {
    ...devices["Desktop Chrome"],
    viewport: { width: 1280, height: 900 },
    deviceScaleFactor: 2,
    timezoneId: "America/New_York",
    locale: "en-US",
  },
});
