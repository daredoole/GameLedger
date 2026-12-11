// Screenshots for the README, from the synthetic demo data. Run with `npm run screenshots`.
import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { expect, open, test } from "./fixtures.mjs";

const ROOT = resolve(import.meta.dirname, "../..");
const DEMO = JSON.parse(readFileSync(join(ROOT, "tools/preview/demo.json"), "utf8"));
const OUT = (name) => join(ROOT, "docs/images", `${name}.png`); // tools/screenshots.sh turns them into WebP
const now = DEMO.generated_at * 1000;
const demo = (edit) => {
  const copy = structuredClone(DEMO);
  if (edit) edit(copy);
  return copy;
};

test("records and goals", async ({ page }) => {
  await open(page, { data: demo(), now });
  const kpis = page.locator("#kpis");
  await expect(kpis.locator(".records")).toBeVisible();
  await kpis.screenshot({ path: OUT("insights"), animations: "disabled" });
});

test("year on year", async ({ page }) => {
  await open(page, { data: demo(), now });
  const panel = page.locator("#mix").locator("xpath=..");
  await panel.scrollIntoViewIfNeeded();
  await expect(page.locator("#mix")).not.toBeEmpty();
  await panel.screenshot({ path: OUT("year-on-year"), animations: "disabled" });
});

test("wrapped", async ({ page }) => {
  await open(page, { data: demo(), now });
  await page.locator("#wrapped-open").click();
  const save = page.locator("#wrapped").getByRole("link", { name: "Save image" });
  await expect(save).toHaveAttribute("href", /^blob:/);
  // The share image itself, as people would post it.
  const download = page.waitForEvent("download");
  await save.click();
  await (await download).saveAs(OUT("wrapped"));
});

test("screen time", async ({ page }) => {
  const data = demo((d) => {
    Object.assign(d.summary.screen_time, {
      limit: 120,
      today_limit: 150,
      today: 140,
      remaining: 10,
      over_limit: false,
      free_day: true,
      bonus: 30,
      request: null,
      curfew_active: false,
    });
  });
  await open(page, { data, now });
  const hero = page.locator("#hero");
  await expect(hero.locator(".limit")).toBeVisible();
  await hero.screenshot({ path: OUT("screen-time"), animations: "disabled" });
});
