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

test("section shortcuts move keyboard focus without changing the Home Assistant route", async ({ page }) => {
  await open(page);
  const route = page.url();
  for (const [name, id] of [["Library", "collection"], ["Friends", "friends-card"], ["Activity", "activity"]]) {
    const shortcut = page.getByRole("navigation").getByRole("button", { name });
    await shortcut.press("Enter");
    await expect(page.locator(`#${id}`)).toBeFocused();
    await expect(page.locator(`#${id}`)).toBeInViewport();
    await expect(page).toHaveURL(route);
  }
});
