import { calls, data, expect, noErrors, open, test } from "./fixtures.mjs";

test("renders every section from the synced data", async ({ page }) => {
  await open(page);
  await expect(page.locator("h1")).toHaveText("GameLedger");
  await expect(page.locator("#hero .eyebrow")).toHaveText("Now playing");
  await expect(page.locator("#hero h2")).toHaveText("Starfall Tactics");
  await expect(page.locator(".prof")).toHaveCount(4);
  await expect(page.locator(".prof").nth(2)).toContainText("Level 214");
  await expect(page.locator("#kpis .kpi")).toHaveCount(6);
  await expect(page.locator("#daily svg")).toBeVisible();
  await expect(page.locator("#achchart svg")).toBeVisible();
  await expect(page.locator("#heat rect").first()).toBeVisible();
  await expect(page.locator("#tod .cell").first()).toBeVisible();
  await expect(page.locator("#top .top-row").first()).toBeVisible();
  await expect(page.locator("#recent .ach").first()).toBeVisible();
  await expect(page.locator("#library .tile")).toHaveCount(12);
  await expect(page.locator("#sync")).toContainText("Synced");
  const summary = await calls(page, "summary");
  expect(summary.length).toBe(1);
  expect((await calls(page, "daily"))[0].days).toBe(371);
  await noErrors(page);
});
