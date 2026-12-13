import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const daily = "[data-section=daily]";
const heat = "[data-section=calendar]";
const selection = " .selection";
const bars = "#daily .bar-hit";
const midnight = Date.parse("2026-12-09T00:00:00-05:00") / 1000;

async function explore(page, count = 1) {
  const fixture = data(d => {
    const row = (day, minutes, extra) => ({
      platform: "steam", id: "900001", name: "Starfall Tactics", day, minutes, ...extra,
    });
    d.daily[371] = d.daily[9200] = [
      row("2026-12-07", 30), row("2026-12-08", 30),
      row("2026-12-09", 40, { src: "imported" }), row("2026-12-09", 20, { est: true }),
      row("2026-12-09", 10, { id: "missing", name: null }),
    ];
    d.sessions[371] = d.sessions[9200] = Array.from({ length: count }, (_, i) => ({
      platform: "steam", game_id: "900001", name: "Starfall Tactics",
      start: midnight - 900 + i * 1800, end: midnight + 900 + i * 1800, source: "steam_log", device: "desktop",
    }));
  });
  await open(page, { views: true, data: fixture });
  await page.click("[aria-controls=activity]");
  await page.click('#f-range [data-v="7"]');
}

test("select a day, drill into its games, then apply it from fullscreen", async ({ page }) => {
  await explore(page);
  const bar = page.locator(daily + selection);
  await page.locator(bars).last().press("Enter");
  await expect(bar.locator("b")).toHaveText("1h 10m");
  await bar.locator("button").click();
  const rows = page.locator("#studio .breakdown button");
  await expect(rows).toHaveCount(2);
  await expect(rows.first()).toContainText("Estimated 20m");
  await expect(rows.first()).toContainText("imported history 40m");
  await expect(rows.last()).toBeDisabled();
  await expect(page.locator("#studio .session-log strong")).toHaveText("15m");
  await rows.first().click();
  await expect(page.locator("#modal")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  const panel = page.locator(daily);
  await panel.getByRole("button", { name: "Zoom in" }).click();
  await expect(bar.locator("b")).toHaveText("1h 10m");
  const hit = page.locator(bars).nth(-2);
  await hit.scrollIntoViewIfNeeded();
  const rect = await hit.boundingBox();
  await page.mouse.move(rect.x + rect.width / 2, rect.y + 10);
  await page.mouse.down();
  await page.mouse.move(rect.x + rect.width / 2 + 2, rect.y + 10);
  await page.mouse.up();
  await expect(bar.locator("b")).toHaveText("30m");
  await page.locator(bars).last().click();
  await panel.getByRole("button", { name: "Expand chart" }).click();
  await page.click("#plot-view .selection button");
  await page.click('#studio button:text-is("Apply dates")');
  await expect(page.locator("#plot-view")).toBeHidden();
  await expect(page.locator("#date-start")).toHaveValue("2026-12-09");
  await expect(page.locator("#date-end")).toHaveValue("2026-12-09");
  await noErrors(page);
});

test("calendar keyboard navigation and resize preserve a day without sessions", async ({ page }) => {
  await explore(page, 0);
  const cell = page.locator('#heat rect[tabindex="0"]');
  await cell.press("Enter");
  await cell.press("ArrowLeft");
  await cell.press(" ");
  await page.setViewportSize({ width: 800, height: 860 });
  await expect(page.locator("#heat rect.picked")).toHaveCount(1);
  await page.click(heat + selection + " button");
  await expect(page.locator("#studio")).toContainText("No individual sessions");
  await page.click('#studio button:text-is("Apply dates")');
  await expect(page.locator("#date-start")).toHaveValue("2026-12-08");
  await noErrors(page);
});

test("drag backwards across bars and page through session history", async ({ page }) => {
  await explore(page, 21);
  const marks = page.locator(bars);
  await marks.last().scrollIntoViewIfNeeded();
  const a = await marks.last().boundingBox(), b = await marks.nth(-3).boundingBox();
  await page.mouse.move(a.x + a.width / 2, a.y + 30);
  await page.mouse.down();
  await page.mouse.move(b.x + b.width / 2, b.y + 30, { steps: 10 });
  await page.mouse.up();
  await expect(page.locator("#daily .picked")).toHaveCount(3);
  await expect(page.locator(daily + selection + " b")).toHaveText("2h 10m");
  await page.click(daily + selection + " button");
  const sessions = page.locator("#studio .session-log > div");
  await expect(sessions).toHaveCount(20);
  await page.click('#studio button:text-is("Show more")');
  await expect(sessions).toHaveCount(21);
  await noErrors(page);
});

test("linked charts and the unlock archive follow the displayed dates", async ({ page }) => {
  await open(page, { views: true });
  await page.click("[aria-controls=activity]");
  await page.locator(bars).nth(-2).hover();
  await expect(page.locator("#achchart .ach-guide")).toHaveAttribute("opacity", "1");
  await page.hover("#achchart .track");
  await expect(page.locator("#daily .linked")).toHaveCount(1);
  await page.click("[data-section=achievements] .selection button");
  await expect(page.locator("#studio .award-row").first()).toBeVisible();
  await noErrors(page);
});

test("chart height is a saved look preference", async ({ page }) => {
  await open(page);
  await page.getByRole("button", { name: "Look and feel" }).click();
  await page.getByRole("slider", { name: "Chart height" }).press("End");
  await page.click('#settings button:text-is("Save")');
  await expect(page.locator("#daily svg").first()).toHaveAttribute("height", "440");
  await noErrors(page);
});

test("Steam Replay has exact monthly totals and estimated days, with filters applied", async ({ page }) => {
  const fixture = data(d => {
    const row = { platform: "steam", id: "900001", name: "Starfall Tactics", minutes: 25, kind: "month", est: true };
    for (const days of [371, 9200]) {
      d.daily[days].push({ ...row, day: "2026-12-09" }, { ...row, day: "2026-11-10" });
      d.daily[days].sort((a, b) => a.day.localeCompare(b.day));
    }
  });
  await open(page, { views: true, data: fixture });
  await page.click("[aria-controls=activity]");
  await page.click('#f-range [data-v="365"]');
  await page.locator(bars).last().click();
  await page.click(daily + selection + " button");
  await expect(page.locator("#studio")).toContainText("days estimated");
  await page.keyboard.press("Escape");
  await page.click("#f-range [data-v=all]");
  const month = page.locator('#daily [data-first="2026-11-01"]');
  await month.click();
  await page.click(daily + selection + " button");
  await expect(page.locator("#studio")).toContainText("exact, from Steam Replay");
  await page.keyboard.press("Escape");
  await page.click("#f-est [data-v=off]");
  await expect(page.locator("#daily .picked")).toHaveCount(0);
  await month.click();
  await page.click(daily + selection + " button");
  await expect(page.locator("#studio")).not.toContainText("Steam Replay");
  await noErrors(page);
});

test.describe("phone", () => {
  test.use({ hasTouch: true, viewport: { width: 320, height: 790 } });
  test("tap a calendar cell and read the breakdown without horizontal scrolling", async ({ page }) => {
    await explore(page);
    await page.locator("#heat rect[role=button]").last().tap();
    await page.locator(heat + selection + " button").tap();
    await expect(page.locator("#studio .break-total strong")).toHaveText("1h 10m");
    expect(await page.locator(".studio-scroll").evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0);
    await noErrors(page);
  });
});
