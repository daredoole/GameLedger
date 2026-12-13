import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const active = "#wrapped .wr-slide[data-active]";
const start = async (page, fixture) => {
  await open(page, { views: true, data: fixture });
  await page.click("[aria-controls=activity]");
  await page.click("#story");
};
const row = (day, minutes, extra = {}) => ({ day, minutes, platform: "steam", id: "900001", name: "Starfall Tactics", ...extra });

test("monthly Wrapped compares matching dates and returns to the same goals", async ({ page }) => {
  const fixture = data(d => {
    d.daily[371] = [row("2026-10-22", 60), row("2026-11-09", 120), row("2026-11-10", 900), row("2026-12-02", 45, { src: "imported" }),
      row("2026-12-05", 20), row("2026-12-06", 15, { id: "900002", name: "Neon Drift" }),
      row("2026-12-06", 500, { est: true })];
  });
  await start(page, fixture);
  await page.fill(".goal-form .search", "Explore the cave");
  await page.click(".goal-form button");
  await page.getByRole("checkbox", { name: "Explore the cave" }).check();
  await page.click(".month-watch");
  const slide = page.locator(active);
  await expect(slide).toContainText("1h 20m");
  await expect(slide).toContainText("2h 0m (−40m)");
  await expect(slide).toContainText("Nov 9, 2026");
  await page.keyboard.press("ArrowRight");
  await expect(slide).toContainText("Starfall Tactics");
  await expect(slide).toContainText("Neon Drift");
  await page.keyboard.press("ArrowRight");
  await expect(slide.locator(".peak")).toHaveText("2");
  await page.keyboard.press("End");
  await expect(slide).toContainText("Goals completed · 1 of 1");
  await page.keyboard.press("Escape");
  await expect(page.locator(".month-watch")).toBeFocused();
  await expect(page.getByRole("checkbox", { name: "Explore the cave" })).toBeChecked();
  await page.getByRole("button", { name: "Previous month" }).click();
  await page.click(".month-watch");
  await expect(slide).toContainText("November 2026");
  await expect(slide).toContainText("17h 0m");
  await expect(slide).toContainText("+16h 0m");
  await page.click("#wrapped .wr-bar button");
  await page.getByRole("button", { name: "Previous month" }).click();
  await page.getByRole("button", { name: "Previous month" }).click();
  await expect(page.locator(".month-watch")).toHaveCount(0);
  await noErrors(page);
});

test("a sparse month on a phone shows a fallback cover and respects platform and motion", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 750 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await start(page, data(d => {
    d.daily[371] = [row("2026-12-01", 5, { name: null, id: "gone" }), row("2026-12-03", 70, { platform: "xbox" })];
    d.timeline = [];
  }));
  await page.keyboard.press("Escape");
  await page.selectOption("#platform-choice", "steam");
  await page.click("#story");
  await page.click(".month-watch");
  await expect(page.locator(active)).toContainText("5m");
  await expect(page.locator(active)).not.toContainText("Previous period");
  await expect(page.locator(".wr-month .wr-slide")).toHaveCount(3);
  const frame = page.locator(".wr-month .wr-slides");
  await frame.dispatchEvent("touchstart", { touches: [{ identifier: 1, clientX: 210, clientY: 220 }] });
  await frame.dispatchEvent("touchend", { changedTouches: [{ identifier: 1, clientX: 50, clientY: 210 }] });
  await expect(page.locator(active)).toContainText("Unknown game");
  await expect(page.locator(active + " .wr-visual")).toHaveCSS("animation-name", "none");
  await page.click(".wr-month .wr-next");
  expect(await page.locator("#wrapped").evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0);
  await noErrors(page);
});
