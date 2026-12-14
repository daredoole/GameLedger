import { calls, data, expect, noErrors, open, test } from "./fixtures.mjs";

const pressed = (page, seg) => page.locator(`#${seg} button[aria-pressed="true"]`);

test("time range buttons re-render and persist; All loads the full history once", async ({ page }) => {
  await open(page);
  await expect(pressed(page, "f-range")).toHaveText("30D");
  for (const [label, sub] of [["7D", "last 7 days"], ["90D", "last 90 days"], ["1Y", "last 365 days"]]) {
    await page.click(`#f-range button:text-is("${label}")`);
    await expect(pressed(page, "f-range")).toHaveText(label);
    await expect(page.locator("#kpis .kpi").first().locator(".sub")).toContainText(sub);
  }
  await expect(page.locator("#daily-sub")).toHaveText("hours per week");
  await page.click('#f-range button:text-is("All")');
  await expect(page.locator("#kpis .kpi").first().locator(".sub")).toContainText("all recorded history");
  await expect.poll(async () => (await calls(page, "daily")).map((c) => c.days)).toEqual([371, 9200]);
  // Already loaded: switching away and back does not fetch again.
  await page.click('#f-range button:text-is("7D")');
  await page.click('#f-range button:text-is("All")');
  expect((await calls(page, "daily")).length).toBe(2);
  expect(await page.evaluate(() => localStorage.gsRange)).toBe("all");
  await noErrors(page);
});

test("platform and estimate filters change every view and persist", async ({ page }) => {
  await open(page);
  await expect(page.locator('#f-platform button[data-v="epic"]')).toBeVisible();
  await page.click('#f-platform button:text-is("Steam")');
  await expect(page.locator("#kpis .kpi").nth(5).locator(".label")).toHaveText("Steam achievements");
  await expect(page.locator("#daily-legend")).toContainText("Steam");
  await expect(page.locator("#daily-legend")).not.toContainText("Xbox");
  await page.click('#f-platform button:text-is("Xbox")');
  await expect(page.locator("#kpis .kpi").nth(5).locator(".label")).toHaveText("Gamerscore");
  await expect(page.locator("#library .tile")).toHaveCount(3);
  await page.click('#f-platform button:text-is("Epic")');
  await expect(page.locator("#recent")).toContainText("No achievements synced yet.");
  await page.click('#f-platform button:text-is("All")');
  await page.click('#f-est button:text-is("Tracked only")');
  await expect(page.locator("#tracking")).not.toContainText("estimates are hatched");
  await page.click('#f-est button:text-is("With estimates")');
  await expect(page.locator("#tracking")).toContainText("estimates are hatched");
  expect(await page.evaluate(() => [localStorage.gsPlatform, localStorage.gsEst])).toEqual(["all", "on"]);
  await noErrors(page);
});

test("saved filters and the range query parameter are restored on load", async ({ page }) => {
  await open(page, { storage: { gsRange: "90", gsPlatform: "xbox", gsEst: "off" } });
  await expect(pressed(page, "f-range")).toHaveText("90D");
  await expect(pressed(page, "f-platform")).toHaveText("Xbox");
  await expect(pressed(page, "f-est")).toHaveText("Tracked only");
  await page.goto("http://ledger.test/?range=7");
  await expect(pressed(page, "f-range")).toHaveText("7D");
});

test("most played switches between this range and lifetime", async ({ page }) => {
  await open(page);
  await page.click('#f-top button:text-is("Lifetime")');
  await expect(page.locator("#top-sub")).toHaveText("all-time totals");
  await page.click('#f-top button:text-is("This range")');
  await expect(page.locator("#top-sub")).toHaveText("last 30 days");
  await page.click('#f-range button:text-is("All")');
  await expect(page.locator("#top-sub")).toHaveText("all recorded history, incl. estimates");
});

test("library search, sort, show filter and show more", async ({ page }) => {
  const many = data((d) => {
    for (let i = 0; i < 70; i++) {
      d.games.push({ platform: "steam", id: String(800000 + i), name: `Backlog Game ${String(i).padStart(2, "0")}`,
        minutes: i % 2 ? 0 : 30 + i, last_played: null, ach_total: i % 3 ? 10 : 0, ach_unlocked: i % 3 ? 10 : 0,
        cover: [], hero: [], devices: [] });
    }
  });
  // No endless loading here, so the button alone decides what loads.
  await page.addInitScript(() => { window.IntersectionObserver = class { observe() {} unobserve() {} }; });
  await open(page, { data: many });
  const count = page.locator("#lib-count");
  await expect(page.locator("#library .tile")).toHaveCount(60);
  await expect(page.locator("#more")).toBeVisible();
  await page.click("#more");
  // 58 synthetic games have play time or achievements, plus the 12 demo games.
  await expect(page.locator("#library .tile")).toHaveCount(70);
  await expect(count).toHaveText("70 of 82");
  await expect(page.locator("#more")).toBeHidden();
  await page.selectOption("#show", "all");
  await expect(count).toHaveText("82");
  await page.selectOption("#show", "played");
  await expect(count).toContainText(" of 82");
  for (const sort of ["hours", "completion", "name", "recent"]) {
    await page.selectOption("#sort", sort);
    await expect(page.locator("#library .tile").first()).toBeVisible();
  }
  await page.selectOption("#sort", "name");
  await expect(page.locator("#library .tile .t").first()).toHaveText("Backlog Game 00");
  await page.fill("#q", "the starfall: tactics™");
  await expect(page.locator("#library .tile")).toHaveCount(1);
  await expect(page.locator("#library .tile .lp")).toContainText("%");
  await page.fill("#q", "");
  await noErrors(page);
});

test("chart tables expand", async ({ page }) => {
  await open(page);
  for (const id of ["daily-table", "ach-table"]) {
    const details = page.locator(`details:has(#${id})`);
    await details.locator("summary").click();
    await expect(page.locator(`#${id} tbody tr`).first()).toBeVisible();
  }
});
