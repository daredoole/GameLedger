import { data, expect, noErrors, open, test } from "./fixtures.mjs";

test.use({ hasTouch: true });
const active = "#wrapped .wr-slide[data-active]";
const annual = (current, previous = {}, extra = {}) => data(d => {
  const minutes = Math.round(Object.values(current).reduce((a, b) => a + b, 0) / 60);
  d.wrapped = { 2026: {
    year: 2026, partial: true, minutes, days_played: Object.keys(current).length,
    top_games: [{ platform: "steam", game_id: "900001", name: "Starfall Tactics", minutes }],
    months: [minutes, ...Array(11).fill(0)], genres: [], achievements: 0, new_games: 1,
    story_seconds: current, previous_story_seconds: previous, ...extra,
  } };
});
const row = (day, minutes, extra = {}) => ({ day, minutes, platform: "steam", id: "900001", name: "Starfall Tactics", ...extra });
async function monthly(page, rows) {
  await open(page, { views: true, data: data(d => { d.daily[371] = rows; d.timeline = []; }) });
  await page.click("[aria-controls=activity]");
  await page.click("#story");
  await page.click(".month-watch");
}
async function jump(page, label) {
  await page.locator(`#wrapped .wr-track button[title="${label}"]`).click();
  const slide = page.locator(active);
  await expect(slide).toHaveAttribute("data-scene", "highlight");
  await expect(slide.locator("canvas")).toBeVisible();
  return slide;
}

test("a rounded five hours is not a milestone until the last recorded second", async ({ page }) => {
  const days = { "2026-01-08": 1, "2026-01-03": 7199, "2026-01-01": 7200, "2026-01-06": 3600 };
  await open(page, { data: annual(days, {}, { longest_streak: { days: 1, ended: "2026-01-06" } }) });
  await page.click("#wrapped-open");
  const slide = await jump(page, "Play time milestone");
  await expect(slide).toContainText("You hit 5 hours");
  await expect(slide).toContainText("Thursday, January 8, 2026");
  await page.keyboard.press("ArrowRight");
  await expect(slide).toContainText("1day in a row");
  await expect(slide).not.toContainText("—");
  await noErrors(page);
});

test("a long run spans a calendar week without repeating the streak on the session slide", async ({ page }) => {
  const days = Object.fromEntries(Array.from({ length: 7 }, (_, i) => [`2026-01-0${i + 1}`, 3600]));
  await open(page, { data: annual(days, {}, {
    longest_streak: { days: 7, ended: "2026-01-07" }, longest_session: { minutes: 60, name: "Starfall Tactics" },
  }) });
  await page.click("#wrapped-open");
  const slide = await jump(page, "Longest streak");
  await expect(slide).toContainText("7 days straight");
  await expect(slide).toContainText("7h 0m of play");
  await page.keyboard.press("ArrowRight");
  await expect(slide).toContainText("longest session");
  await expect(slide).not.toContainText("days in a row");
  await noErrors(page);
});

test("a big shift in recorded weekends outranks a milestone and explains both shares", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 568 });
  await open(page, { data: annual(
    { "2026-01-01": 3600, "2026-01-02": 3600, "2026-01-03": 14400, "2026-01-04": 14400 },
    { "2025-01-01": 14400, "2025-01-02": 14400, "2025-01-04": 3600, "2025-01-05": 3600 }
  ) });
  await page.click("#wrapped-open");
  const slide = await jump(page, "Weekend shift");
  await expect(slide).toContainText("Weekends gained ground");
  await expect(slide).toContainText("2025 → 2026");
  await expect(slide).toContainText("80% of recorded play, compared with 20%");
  expect(await slide.evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0);
  await noErrors(page);
});

test("monthly Wrapped compares matching days, ignoring estimates and the rest of the previous month", async ({ page }) => {
  await monthly(page, [
    row("2026-11-01", 120), row("2026-11-02", 30), row("2026-11-03", 30), row("2026-11-07", 120), row("2026-11-10", 900),
    row("2026-12-01", 120), row("2026-12-02", 120), row("2026-12-05", 30), row("2026-12-06", 30),
    row("2026-12-06", 900, { est: true }),
  ]);
  const slide = await jump(page, "Weekend shift");
  await expect(slide).toContainText("Weekdays gained ground");
  await expect(slide).toContainText("20% of recorded play, compared with 80%");
  await expect(slide).toContainText("Nov 9, 2026");
  await noErrors(page);
});

test("monthly streaks combine copies, take the latest tie and skip days under five minutes", async ({ page }) => {
  await monthly(page, [
    row("2026-12-01", 10), row("2026-12-02", 10), row("2026-12-03", 10), row("2026-12-04", 299.6/60),
    row("2026-12-05", 2), row("2026-12-05", 3, { platform: "xbox", src: "imported" }),
    row("2026-12-06", 12), row("2026-12-07", 15),
  ]);
  const slide = await jump(page, "Longest streak");
  await expect(slide).toContainText("Dec 5, 2026 – Dec 7, 2026");
  await expect(slide).toContainText("32m of play");
  await noErrors(page);
});

test("small changes below 25 points and short runs leave the recap compact", async ({ page }) => {
  await monthly(page, [
    row("2026-11-01", 5), row("2026-11-02", 5), row("2026-11-03", 5), row("2026-11-07", 5),
    row("2026-12-01", 5), row("2026-12-02", 5), row("2026-12-05", 10), row("2026-12-06", 5),
  ]);
  await expect(page.locator(".wr-month .wr-slide")).toHaveCount(3);
  await noErrors(page);
});

test("pause reveals the full statistic, motion stays optional and swiping stops playback", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 568 });
  await monthly(page, [row("2026-12-02", 90), row("2026-12-05", 120), row("2026-12-09", 90)]);
  const button = name => page.locator("#wrapped").getByRole("button", { name, exact: true });
  const stat = page.locator(active + " .wr-big");
  const motion = button("Reduce motion");
  await expect(stat).toHaveCSS("animation-name", "wr-stat");
  await button("Play slideshow").click();
  await button("Pause slideshow").click();
  await expect(stat).toHaveCSS("animation-name", "none");
  await expect(stat).toHaveText("5h 0m");
  await motion.click();
  await expect(motion).toHaveAttribute("aria-pressed", "true");
  await button("Next slide").click();
  await expect(stat).toHaveCSS("animation-name", "none");
  await expect(page.locator(active + " .wr-visual")).toHaveCSS("animation-name", "none");
  await page.keyboard.press("Escape");
  await page.click(".month-watch");
  await expect(motion).toHaveAttribute("aria-pressed", "true");
  await motion.click();
  await expect(motion).toHaveAttribute("aria-pressed", "false");
  await button("Play slideshow").click();
  const frame = page.locator(".wr-slides");
  await frame.dispatchEvent("touchstart", { touches: [{ identifier: 1, clientX: 200, clientY: 120 }] });
  await frame.dispatchEvent("touchend", { changedTouches: [{ identifier: 1, clientX: 90, clientY: 120 }] });
  await expect(button("Play slideshow")).toBeVisible();
  await page.clock.fastForward(8500);
  await expect(page.locator(active)).toContainText("Your top game");
  await expect(stat).toHaveCSS("animation-name", "wr-stat");
  await expect(await jump(page, "Play time milestone")).toContainText("December 9, 2026");
  await noErrors(page);
});

test("system motion settings apply immediately and the controls fit a short landscape view", async ({ page }) => {
  await page.setViewportSize({ width: 550, height: 360 });
  await open(page, { language: "de", data: annual({ "2026-01-01": 7200, "2026-01-03": 7200, "2026-01-06": 3600 }) });
  await page.click("#wrapped-open");
  const slide = await jump(page, "Meilenstein der Spielzeit");
  await expect(slide).toContainText("5 Stunden erreicht");
  const nav = page.locator(".wr-nav");
  expect(await nav.evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0);
  await expect(page.locator(".wr-motion")).toBeVisible();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(page.locator(".wr-motion")).toBeHidden();
  await expect(slide.locator(".wr-title")).toHaveCSS("animation-name", "none");
  await page.keyboard.press("Home");
  await expect(page.locator(active + " .wr-big")).toHaveCSS("animation-name", "none");
  await noErrors(page);
});

test("minute conversion keeps the exact five-hour crossing date", async ({ page }) => {
  await monthly(page, [123, 16363, 705, 809].map((seconds, i) => row(`2026-12-0${1+2*i}`, seconds/60)));
  const slide = await jump(page, "Play time milestone");
  await expect(slide).toContainText("December 7, 2026");
  await noErrors(page);
});

test("a fractionally short total does not earn a five-hour milestone", async ({ page }) => {
  await monthly(page, [1, 3, 5, 7].map(day => row(`2026-12-0${day}`, 4499.6/60)));
  await expect(page.locator("#wrapped .wr-slide[data-active]")).toBeVisible();
  await expect(page.locator('#wrapped [data-scene="highlight"]')).toHaveCount(0);
  await noErrors(page);
});
