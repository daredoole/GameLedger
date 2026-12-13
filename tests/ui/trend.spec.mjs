import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const history = () => data(d => {
  const row = (day, minutes, platform = "steam", est = false) =>
    ({ day, minutes, platform, est, id: "900001", name: "Starfall Tactics" });
  d.daily["371"] = d.daily["9200"] = [
    row("2026-11-25", 600), row("2026-11-26", 20), row("2026-12-02", 10),
    row("2026-12-03", 15), row("2026-12-03", 10, "xbox"),
    row("2026-12-07", 60, "steam", true), row("2026-12-09", 5),
  ];
});

test("running totals follow both period boundaries, platform, estimates and chart controls", async ({ page }) => {
  await page.setViewportSize({ width: 1758, height: 980 });
  await open(page, { data: history(), views: true });
  await page.click("[aria-controls=activity]");
  await page.click("#f-range [data-v='7']");
  const scrub = page.locator("#trend [role=slider]");
  const totals = text => expect(scrub).toHaveAttribute("aria-valuetext", text);
  await totals("Dec 9, 2026 · 1h 30m, Dec 2, 2026 · 30m");
  await expect(page.locator("#trend-key")).toContainText("With estimates");
  await scrub.hover({ position: { x: 1, y: 20 } });
  await expect(page.locator("#tip")).toContainText("25m");
  await scrub.focus();
  await scrub.press("End");
  await scrub.press("ArrowLeft");
  await expect(page.locator("#tip")).toContainText("1h 25m");
  await scrub.press("Home");
  await totals("Dec 3, 2026 · 25m, Nov 26, 2026 · 20m");
  await scrub.press("Tab");
  await page.click("#f-est [data-v=off]");
  await totals("Dec 9, 2026 · 30m, Dec 2, 2026 · 30m");
  await page.selectOption("#platform-choice", "steam");
  await totals("Dec 9, 2026 · 20m, Dec 2, 2026 · 30m");
  await expect(page.locator("#trend-key")).not.toContainText("With estimates");
  await page.click("#period .expand");
  await page.click("#plot-view .plus");
  await expect(page.locator("#plot-view #trend .plot-axis")).toBeVisible();
  await page.click("#plot-view .reset");
  await page.click("#plot-view .expand");
  await page.click("#f-range [data-v=all]");
  await expect(page.locator("#trend-key span")).toHaveCount(1);
  await totals("Dec 9, 2026 · 10h 50m");
  await noErrors(page);
});

test("a narrow recap compares single days and explains empty selections", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await open(page, { data: history(), views: true });
  await page.click("[aria-controls=activity]");
  const select = async (start, end = start) => {
    await page.fill("#date-start", start);
    await page.fill("#date-end", end);
    await page.click("#date-form [type=submit]");
  };
  await select("2026-12-08");
  await expect(page.locator("#one-day b")).toHaveText(["0m", "1h 0m"]);
  await expect(page.locator("#period .plot")).toBeHidden();
  await select("2026-12-05");
  await expect(page.locator("#trend .empty")).toBeVisible();
  await expect(page.locator("#period .plot-tools")).toBeHidden();
  await select("2026-12-02", "2026-12-03");
  await expect(page.locator("#trend [role=slider]")).toHaveAttribute("aria-valuemax", "2");
  await expect(page.locator("#period .plot-tools")).toBeVisible();
  for (const width of [320, 390, 620, 1060, 1280, 1758]) {
    await page.setViewportSize({ width, height: 900 });
    await expect.poll(() => page.locator("#period").evaluate(el =>
      el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
  }
  await noErrors(page);
});

test("changing layout before visiting Insights and dates at the edge of recorded history", async ({ page }) => {
  await open(page, { views: true });
  await page.click("#look");
  await page.locator("#settings").getByRole("button", { name: "Compact", exact: true }).click();
  await page.keyboard.press("Escape");
  await page.click("[aria-controls=activity]");
  await expect(page.locator("#trend svg")).toBeVisible();
  const earliest = await page.locator("#date-start").getAttribute("min");
  await page.fill("#date-start", earliest);
  await page.fill("#date-end", earliest);
  await page.click("#date-form [type=submit]");
  await expect(page.locator("#trend .empty")).toBeVisible();
  await expect(page.locator("#recap button")).toHaveCount(0);
  await noErrors(page);
});

test.describe("touch", () => {
  test.use({ hasTouch: true });
  test("tap for corresponding dates and totals", async ({ page }) => {
    await open(page, { data: history() });
    await page.click("#f-range [data-v='7']");
    await page.locator("#trend [role=slider]").tap({ position: { x: 1, y: 15 } });
    await expect(page.locator("#tip")).toContainText("Nov 26, 2026");
    await expect(page.locator("#tip")).toContainText("25m");
    await noErrors(page);
  });
});
