// Screen time in the hero: today's play against the daily limit, and the curfew.
import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const row = (page) => page.locator("#hero .limit");
const withScreenTime = (st) =>
  data((d) => {
    if (st === undefined) delete d.summary.screen_time;
    else d.summary.screen_time = { ...d.summary.screen_time, ...st };
  });

test("the hero shows play against the limit and the curfew window", async ({ page }) => {
  await open(page);
  await expect(row(page)).toHaveClass(/\bok\b/);
  await expect(row(page)).toContainText("5h 54m of 8h today · 2h 6m left");
  const meter = row(page).getByRole("progressbar", { name: "Play time today against the daily limit" });
  await expect(meter).toHaveAttribute("aria-valuenow", "354");
  await expect(meter).toHaveAttribute("aria-valuemax", "480");
  await expect(meter.locator("i")).toHaveAttribute("style", /width: 73\.8%/);
  await expect(row(page).locator(".chip")).toHaveText("Curfew 22:00–07:00");
  await expect(row(page).locator(".chip")).not.toHaveClass(/\bon\b/);
  await noErrors(page);
});

test("the meter warns near the limit and says when it is reached", async ({ page }) => {
  await open(page, { data: withScreenTime({ today: 400, remaining: 80, curfew: false }) });
  await expect(row(page)).toHaveClass(/\bwarn\b/);
  await expect(row(page).locator(".chip")).toHaveCount(0);
  await expect(row(page)).toContainText("6h 40m of 8h today · 1h 20m left");

  await open(page, { data: withScreenTime({ limit: 90, today: 125, remaining: 0, over_limit: true }) });
  await expect(row(page)).toHaveClass(/\bover\b/);
  await expect(row(page)).toContainText("2h 5m of 1h 30m today · limit reached");
  await expect(row(page).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "90");
  await expect(row(page).locator(".meter i")).toHaveAttribute("style", /width: 100%/);
  await noErrors(page);
});

test("an active curfew stands out; curfew alone has no meter", async ({ page }) => {
  await open(page, { data: withScreenTime({ limit: 0, remaining: null, over_limit: false, curfew_active: true }) });
  await expect(row(page).getByRole("progressbar")).toHaveCount(0);
  await expect(row(page).locator(".chip.on")).toHaveText("Curfew now · 22:00–07:00");
  await noErrors(page);
});

test("no limit and no curfew, or an older backend, show nothing", async ({ page }) => {
  await open(page, { data: withScreenTime({ limit: 0, curfew: false }) });
  await expect(page.locator("#hero h2")).toBeVisible();
  await expect(row(page)).toHaveCount(0);
  await open(page, { data: withScreenTime(undefined) });
  await expect(page.locator("#hero h2")).toBeVisible();
  await expect(row(page)).toHaveCount(0);
  await noErrors(page);
});

test("curfew text from the backend stays plain text", async ({ page }) => {
  await open(page, { data: withScreenTime({ curfew_start: "<img src=x onerror=alert(1)>", curfew_end: "07:00" }) });
  await expect(row(page).locator(".chip")).toHaveText("Curfew <img src=x onerror=alert(1)>–07:00");
  await expect(row(page).locator("img")).toHaveCount(0);
  await noErrors(page);
});

test("today's limit counts days off and bonus time", async ({ page }) => {
  const dayOff = {
    limit: 60,
    weekend_limit: 180,
    free_day: true,
    bonus: 30,
    today_limit: 210,
    today: 100,
    remaining: 110,
  };
  await open(page, { data: withScreenTime(dayOff) });
  await expect(row(page)).toContainText("1h 40m of 3h 30m today on a day off, with 30m bonus · 1h 50m left");
  await expect(row(page).getByRole("progressbar")).toHaveAttribute("aria-valuemax", "210");
  await open(page, { data: withScreenTime({ ...dayOff, free_day: false, bonus: 60, today_limit: 120 }) });
  await expect(row(page)).toContainText("1h 40m of 2h today, with 1h bonus · ");
  await open(page, { data: withScreenTime({ limit: 60, today_limit: 0, curfew: false }) }); // no limit on a day off
  await expect(row(page)).toHaveCount(0);
  await noErrors(page);
});

test("asking a parent for more time, and the answer", async ({ page }) => {
  const short = { limit: 90, today_limit: 90, today: 80, remaining: 10, over_limit: false, request: null };
  await open(page, { data: withScreenTime({ ...short, remaining: 60, today: 30 }) });
  await expect(row(page).getByRole("button", { name: "Ask for more time" })).toHaveCount(0); // plenty left
  await open(page, { data: withScreenTime(short) });
  const ask = row(page).getByRole("button", { name: "Ask for more time" });
  await expect(ask).toHaveAttribute("title", "Asks a parent for 30 more minutes today");
  await page.evaluate(() => {
    window.__GL__.data.summary.screen_time.request = { minutes: 30, at: 1, status: "pending" };
  });
  await ask.click();
  await expect
    .poll(() => page.evaluate(() => window.calls.filter((c) => c.type === "game_ledger/request_time")))
    .toEqual([{ type: "game_ledger/request_time", minutes: 30 }]);
  await expect(row(page).getByRole("status")).toHaveText("Asked for 30m more · waiting");
  await expect(row(page).getByRole("button", { name: "Ask for more time" })).toHaveCount(0);
  await expect(page.locator("#modal")).not.toBeVisible(); // the hero's own click did not open the game

  const over = { ...short, today: 95, remaining: 0, over_limit: true };
  await open(page, { data: withScreenTime({ ...over, request: { minutes: 60, at: 1, status: "approved" } }) });
  await expect(row(page).getByRole("status")).toHaveText("1h more given");
  await open(page, { data: withScreenTime({ ...over, request: { minutes: 30, at: 1, status: "declined" } }) });
  await expect(row(page).getByRole("status")).toHaveText("Not this time");
  await expect(row(page).getByRole("button", { name: "Ask for more time" })).toBeVisible(); // may ask again

  await open(page, { data: withScreenTime(over), fail: { request_time: true } });
  await row(page).getByRole("button", { name: "Ask for more time" }).click();
  await expect(row(page).getByRole("button", { name: "Could not ask · try again" })).toBeEnabled();
  await noErrors(page);
});
