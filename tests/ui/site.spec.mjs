// The documentation site: its landing page, and the demo that runs the Games page on made-up data.
// Served here as tools/build_site.sh lays it out in _site; these pages are not part of the panel's coverage.
import { existsSync, readFileSync } from "node:fs";
import { extname, join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { NOW } from "./fixtures.mjs";

const ROOT = join(import.meta.dirname, "..", "..");
const TYPES = {
  ".html": "text/html",
  ".js": "text/javascript",
  ".json": "application/json",
  ".svg": "image/svg+xml",
  ".webp": "image/webp",
};
// The site's paths, mapped to the files tools/build_site.sh copies there.
const SITE = [
  [/^\/$/, "tools/site/index.html"],
  [/^\/images\/(.+)$/, "docs/images/$1"],
  [/^\/demo\/$/, "tools/site/demo/index.html"],
  [/^\/demo\/demo\.json$/, "tests/ui/fixtures/demo.json"],
  [/^\/demo\/game-ledger-panel\.js$/, "custom_components/game_ledger/frontend/game-ledger-panel.js"],
];

async function serve(page) {
  const missing = [];
  await page.route("http://site.test/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    const hit = SITE.find(([re]) => re.test(path));
    const file = hit && join(ROOT, path.replace(hit[0], hit[1]));
    if (!file || !existsSync(file)) {
      missing.push(path);
      return route.fulfill({ status: 404, body: "" });
    }
    return route.fulfill({ body: readFileSync(file), contentType: TYPES[extname(file)] });
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  return { missing, errors };
}

test("the landing page: every image loads, links to the demo, and passes axe", async ({ page }) => {
  const { missing, errors } = await serve(page);
  await page.goto("http://site.test/");
  for (const img of await page.locator("img").all()) {
    await img.scrollIntoViewIfNeeded();
    await expect.poll(() => img.evaluate((i) => i.complete && i.naturalWidth > 0)).toBe(true);
  }
  await expect(page.getByRole("link", { name: "Try the demo" })).toHaveAttribute("href", "demo/");
  const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
  expect(axe.violations.map((v) => v.id)).toEqual([]);
  expect(missing).toEqual([]);
  expect(errors).toEqual([]);
});

test("the demo runs the Games page, changes its language, and saves nothing", async ({ page }) => {
  const { missing, errors } = await serve(page);
  await page.clock.install({ time: NOW });
  await page.goto("http://site.test/demo/");
  await expect(page.locator("body[data-ready]")).toBeAttached();
  await expect(page.getByRole("heading", { name: "Library" })).toBeVisible();
  await expect(page.locator("#kpis .kpi").first()).toBeVisible();

  // A change is refused, and says so.
  await page.locator("#library button").first().click();
  await page.locator(".your-notes").getByRole("combobox", { name: "Status" }).selectOption("playing");
  await expect(page.locator(".your-notes [role=status]")).toHaveText("Could not save. Try again.");
  await page.keyboard.press("Escape");

  // Settings opens with the options form, as an admin would see it.
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.getByRole("button", { name: "Save options" })).toBeVisible();
  await page.keyboard.press("Escape");

  await page.getByRole("combobox", { name: "Language" }).selectOption("de");
  await expect(page).toHaveURL(/\?lang=de$/);
  await expect(page.getByRole("heading", { name: "Bibliothek" })).toBeVisible();
  expect(missing).toEqual([]);
  expect(errors).toEqual([]);
});

test("the demo picks a language it has from the address or the browser, else English", async ({ page }) => {
  await serve(page);
  await page.clock.install({ time: NOW });
  await page.goto("http://site.test/demo/?lang=fr");
  await expect(page.getByRole("heading", { name: "Bibliothèque" })).toBeVisible();
  await page.goto("http://site.test/demo/?lang=nl");
  await expect(page.getByRole("heading", { name: "Library" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Language" })).toHaveValue("en");
});
