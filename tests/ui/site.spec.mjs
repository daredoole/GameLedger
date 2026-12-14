// The documentation site: its landing page, and the demo that runs the Games page on made-up data.
// Served here as tools/build_site.sh lays it out in _site; these pages are not part of the panel's coverage.
import { readFileSync } from "node:fs";
import { serve } from "./site-server.mjs";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { NOW } from "./fixtures.mjs";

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

test("Marketplace links open the integration and keep an older HACS option", async ({ page }) => {
  await serve(page);
  await page.goto("http://site.test/");
  const repo = "https://my.home-assistant.io/redirect/marketplace_repository/?owner=daredoole&repository=GameLedger&category=integration";
  const legacy = repo.replace("marketplace_repository", "hacs_repository");
  for (const name of ["Open in Marketplace", "Open GameLedger in Marketplace"]) {
    await expect(page.getByRole("link", { name, exact: true })).toHaveAttribute("href", repo);
  }
  const setup = page.getByRole("region", { name: "Set up" });
  await expect(setup).toContainText("Settings → Marketplace → Add from link");
  await expect(setup.locator("code")).toHaveText("daredoole/GameLedger");
  await expect(setup.getByRole("link", { name: /in HACS/ })).toHaveAttribute("href", legacy);
  const readme = readFileSync(new URL("../../README.md", import.meta.url), "utf8").replaceAll("&amp;", "&");
  expect(readme).toContain(`href="${repo}"><img src="https://my.home-assistant.io/badges/marketplace_repository.svg"`);
  expect(readme).toContain(`(${legacy})`);
  await page.setViewportSize({ width: 320, height: 760 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("the demo runs the Games page, changes its language, and saves nothing", async ({ page }) => {
  const { missing, errors } = await serve(page);
  await page.clock.install({ time: NOW });
  await page.goto("http://site.test/demo/");
  await expect(page.locator("body[data-ready]")).toBeAttached();
  await expect(page.locator("#hero")).toBeVisible();
  await expect(page.locator("#kpis .kpi").first()).toBeAttached();

  await page.getByRole("button", { name: "View game" }).press("Enter");
  await expect(page.locator("#modal h2")).toHaveText("Starfall Tactics");
  await expect(page.locator("#modal .m-actions a")).toHaveCount(2);
  await expect(page.getByRole("link", { name: "Search Steam ↗" })).toHaveAttribute("href", "https://store.steampowered.com/search/?term=Starfall%20Tactics");
  await expect(page.getByRole("link", { name: "Search Xbox ↗" })).toHaveAttribute("href", "https://www.xbox.com/search/results?q=Starfall%20Tactics");
  await expect(page.locator("#modal .m-hero")).toHaveCSS("background-image", /starfall\.webp/);
  const shots = page.locator("#modal .shot img");
  await expect(shots).toHaveCount(4);
  for (const shot of await shots.all()) {
    await shot.scrollIntoViewIfNeeded();
    await expect.poll(() => shot.evaluate(img => img.naturalWidth)).toBeGreaterThan(0);
  }
  const desktop = page.viewportSize();
  await page.setViewportSize({ width: 320, height: 780 });
  for (const area of [".game-detail", ".m-actions", ".ach-list"]) {
    await expect.poll(() => page.locator("#modal " + area).evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  }
  await page.setViewportSize(desktop);
  await page.locator("#modal .m-head .xbox").click();
  await expect(page.locator("#modal .m-stats")).toContainText("lifetime on Xbox");
  await expect(page.locator("#modal .m-actions a")).toHaveCount(2);
  await page.locator("#modal .m-head .steam").click();
  await expect(page.locator("#modal .m-stats")).toContainText("lifetime on Steam");
  await page.keyboard.press("Escape");

  // Browsing the library keeps the artwork, chart controls and store links.
  await page.locator("[aria-controls=collection]").click();
  await page.locator("#library button").first().click();
  await expect(page.locator("#modal .m-hero")).toHaveCSS("background-image", /scene-00\.webp/);
  const zoom = page.locator("#modal .mini .plus .symbol");
  await expect(zoom).toBeVisible();
  expect((await zoom.boundingBox()).height).toBeLessThan(24);
  await page.locator("#modal .step-next").click();
  await expect(page.locator("#modal h2")).toHaveText("Starfall Tactics");
  await expect(page.locator("#modal .m-actions a")).toHaveCount(2);
  await page.locator("#modal .m-head .xbox").click();
  await expect(page.locator("#modal .m-stats")).toContainText("lifetime on Xbox");
  await page.locator("#modal .step-prev").click();
  await expect(page.locator("#modal .m-hero")).toHaveCSS("background-image", /scene-00\.webp/);

  // A change is refused, and says so.
  await page.locator(".your-notes").getByRole("combobox", { name: "Status" }).selectOption("playing");
  await expect(page.locator(".your-notes [role=status]")).toHaveText("Could not save. Try again.");
  await page.keyboard.press("Escape");

  // Settings opens with the options form, as an admin would see it.
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.getByRole("button", { name: "Save options" })).toBeVisible();
  await page.keyboard.press("Escape");

  await page.getByRole("combobox", { name: "Language" }).selectOption("de");
  await expect(page).toHaveURL(/\?lang=de$/);
  await page.locator("[aria-controls=collection]").click();
  await expect(page.getByRole("heading", { name: "Bibliothek" })).toBeVisible();
  expect(missing).toEqual([]);
  expect(errors).toEqual([]);
});

test("the demo picks a language it has from the address or the browser, else English", async ({ page }) => {
  await serve(page);
  await page.clock.install({ time: NOW });
  await page.goto("http://site.test/demo/?lang=fr");
  await page.locator("[aria-controls=collection]").click();
  await expect(page.getByRole("heading", { name: "Bibliothèque" })).toBeVisible();
  await page.goto("http://site.test/demo/?lang=nl");
  await page.locator("[aria-controls=collection]").click();
  await expect(page.getByRole("heading", { name: "Library" })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Language" })).toHaveValue("en");
});

test("a link to the library lands on the collection after the demo loads", async ({ page }) => {
  await serve(page);
  await page.goto("http://site.test/demo/#collection");
  await expect(page.locator("#library button").first()).toBeInViewport();
  await expect(page.locator("#collection")).toBeFocused();
});

test("the Wrapped link opens the year picker even if the demo has no review yet", async ({ page }) => {
  const { missing, errors } = await serve(page);
  await page.goto("http://site.test/");
  await page.getByRole("link", { name: "Try Wrapped" }).click();
  await expect(page.locator("#wrapped")).toBeVisible();
  await expect(page.locator("#wrapped .years button")).toHaveCount(2);
  await page.keyboard.press("Escape");
  await expect(page.locator("#wrapped")).toBeHidden();
  expect(errors).toEqual([]);
  expect(missing).toEqual([]);
});
