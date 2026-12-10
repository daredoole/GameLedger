import { DEMO, data, expect, noErrors, open, test } from "./fixtures.mjs";

const T = DEMO.generated_at;
const DAYS = 86400;
/** Local (New York) day key `offset` days from the fixture's "now". */
const day = (offset) =>
  new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" }).format(new Date((T + offset * DAYS) * 1000));
const row = (platform, id, name, offset, minutes, extra = {}) => ({ platform, id, name, day: day(offset), minutes, est: 0, ...extra });
const only = (d, rows) => { d.daily = { 371: rows, 9200: rows }; };

/** Text of the tooltip after a pointer move over each element matching `selector`. */
async function tips(page, selector) {
  return page.evaluate((sel) => [...document.querySelectorAll(sel)].map((el) => {
    const r = el.getBoundingClientRect();
    el.dispatchEvent(new PointerEvent("pointermove", { clientX: r.left + 1, clientY: r.top + 1, bubbles: true }));
    return document.querySelector("#tip").textContent;
  }), selector);
}

test("games without a name, odd names and every 'last played' age", async ({ page }) => {
  const odd = data((d) => {
    d.games.push(
      { platform: "xbox", id: "NONAME", name: null, minutes: 50, last_played: T - 40 * DAYS, ach_total: 5, ach_unlocked: null, cover: [], hero: [], devices: [] },
      { platform: "steam", id: "BANG", name: "!!!", minutes: 20, last_played: T - 400 * DAYS, cover: [], hero: [], devices: [] },
      { platform: "xbox", id: "FRESH-X", name: "Fresh Start", minutes: undefined, last_played: T - 60, cover: [], hero: [], devices: [] },
      { platform: "steam", id: "FRESH", name: "Fresh Start", minutes: 15, last_played: T - 30, cover: [], hero: [], devices: [] },
    );
    d.game["xbox/NONAME"] = {
      game: { platform: "xbox", id: "NONAME", name: null, minutes: 50, last_played: null, ach_total: 0, ach_unlocked: 3, score_total: 10, score_unlocked: null, cover: [], hero: [] },
      achievements: [], sessions: [],
      daily: [row("xbox", "NONAME", null, -2, 20), row("xbox", "NONAME", null, -1, 30)],
    };
    d.daily["371"].push(row("xbox", "GHOST", null, -1, 5000), row("steam", "900001", "Starfall Tactics", 1, 30));
  });
  await open(page, { data: odd });
  await page.selectOption("#sort", "name");
  await expect(page.locator("#library .tile .t", { hasText: "Unknown game" })).toHaveCount(1);
  await expect(page.locator("#library .tile", { hasText: "!!!" }).locator(".lp")).toHaveText("1.1 y ago");
  await expect(page.locator("#library .tile", { hasText: "Unknown game" }).locator(".lp")).toHaveText("0% · 1 mo ago");
  await expect(page.locator("#library .tile", { hasText: "Fresh Start" }).locator(".lp")).toHaveText("just now");
  await page.click('#f-top button:text-is("This range")');
  await expect(page.locator("#top")).toContainText("Unknown game");
  const texts = await tips(page, "#daily .bar-hit[tabindex='0']");
  expect(texts.some((t) => t.includes("Unknown"))).toBe(true);
  await page.locator("#library .tile", { hasText: "Unknown game" }).click();
  const dlg = page.locator("#modal");
  await expect(dlg.locator("h2")).toHaveText("Unknown game");
  await expect(dlg.locator(".m-stats")).toContainText("—");
  await expect(dlg.locator(".m-stats")).toContainText("achievements unlocked");
  await expect(dlg.locator(".m-stats")).toContainText("0/10");
  const mini = await tips(page, "#modal .chart svg > rect");
  expect(mini.every((t) => !t.includes("estimated"))).toBe(true);
  await noErrors(page);
});

test("missing summary fields fall back to sensible defaults", async ({ page }) => {
  const sparse = data((d) => {
    delete d.summary.status;
    delete d.summary.live;
    d.summary.configured = { steam: true, xbox: true };
    delete d.summary.profiles.epic;
    delete d.summary.profiles.psn;
    delete d.summary.profiles.steam.avatar_url;
    delete d.summary.profiles.xbox.name;
    d.summary.idle = null;
    d.summary.last = { platform: "steam", game_id: "900004", name: "Tiny Harbor", last_played: T - 5000 };
    const g = d.games.find((x) => x.id === "900004");
    g.ach_unlocked = null;
    d.game["steam/900004"].game.ach_unlocked = null;
    d.game["steam/900004"].game.score_total = 0;
  });
  await open(page, { data: sparse });
  await expect(page.locator("#hero .hero-meta")).toContainText("0/22 achievements");
  await expect(page.locator(".prof")).toHaveCount(2);
  await expect(page.locator(".prof img").first()).toHaveAttribute("src", "data:,");
  await expect(page.locator("#kpis .kpi").nth(5).locator(".sub")).toHaveText("Xbox");
  await expect(page.locator("#sync")).toContainText("Waiting for first sync");
  await expect(page.locator('#f-platform button[data-v="epic"]')).toBeVisible(); // Epic games are still in the library
  await page.locator("#hero .hero-main").click();
  await expect(page.locator("#modal .m-stats")).toContainText("0% achievements");
  await noErrors(page);
});

test("Steam Replay months: exact monthly totals, week and month views, and their tooltips", async ({ page }) => {
  const replay = data((d) => {
    const months = [-100, -500].map((o) => row("steam", "900002", "Neon Drift", o, 600, { est: 1, kind: "month" }));
    d.daily["371"].push(months[0]);
    d.daily["9200"].push(...months);
    d.summary.estimates = { ...(d.summary.estimates || {}), replay_years: [2022, 2025], undated: { steam: 120, xbox: 30 } };
  });
  await open(page, { data: replay });
  await page.click('#f-range button:text-is("1Y")');
  await expect(page.locator("#kpis .kpi").first().locator(".sub")).toContainText("Steam Replay");
  await expect(page.locator("#tracking")).toContainText("Steam 2022–2025 exact per month");
  await expect(page.locator("#tracking")).toContainText("2.5 h undated");
  let texts = await tips(page, "#daily .bar-hit[tabindex='0']");
  expect(texts.some((t) => t.includes("Steam Replay monthly total, days estimated"))).toBe(true);
  expect(texts.some((t) => t.includes("spread across days"))).toBe(true);
  await page.click('#f-range button:text-is("All")');
  await expect(page.locator("#daily-sub")).toHaveText("hours per month");
  texts = await tips(page, "#daily .bar-hit[tabindex='0']");
  expect(texts.some((t) => t.includes("exact, from Steam Replay"))).toBe(true);
  expect(texts.some((t) => t.includes("estimated"))).toBe(true);
  await page.click('#f-platform button:text-is("Xbox")');
  await expect(page.locator("#tracking")).not.toContainText("exact per month");
  await noErrors(page);
});

test("axis steps for small totals", async ({ page }) => {
  await open(page, { data: data((d) => only(d, [row("steam", "900001", "Starfall Tactics", -1, 20)])) });
  await expect(page.locator("#daily .axis")).toContainText("0.20h");
  await page.evaluate((x) => { window.__GL__.data = x; }, data((d) => only(d, [row("steam", "900001", "Starfall Tactics", -1, 96)])));
  await page.clock.runFor(300000);
  await expect(page.locator("#daily .axis")).toContainText("0.5h");
});

test("a short history: All starts a week back and the achievement line is one point", async ({ page }) => {
  const short = data((d) => {
    only(d, [row("steam", "900001", "Starfall Tactics", 0, 60), row("steam", "900001", "Starfall Tactics", -1, 30)]);
    d.timeline = [{ platform: "steam", day: day(0), count: 3 }, { platform: "xbox", day: day(0), count: 3 }];
  });
  await open(page, { data: short });
  await page.click('#f-range button:text-is("All")');
  await expect(page.locator("#daily .bar-hit")).toHaveCount(7);
  await expect(page.locator("#achchart svg text", { hasText: "Steam 3" })).toHaveCount(1);
  const ys = await page.locator("#achchart svg text").evaluateAll((els) =>
    els.filter((e) => /^(Steam|Xbox) 3$/.test(e.textContent)).map((e) => +e.getAttribute("y")));
  expect(Math.abs(ys[0] - ys[1])).toBeGreaterThanOrEqual(16);
  await page.locator("#achchart svg").hover({ position: { x: 200, y: 100 } });
  await expect(page.locator("#tip")).toContainText("Steam");
});

test("calendar tooltips tell estimated days from played days", async ({ page }) => {
  const mixed = data((d) => only(d, [
    row("steam", "900001", "Starfall Tactics", -3, 60, { est: 1 }),
    row("steam", "900001", "Starfall Tactics", -2, 60),
    row("steam", "900002", "Neon Drift", -2, 20, { est: 1 }),
  ]));
  await open(page, { data: mixed });
  const texts = await tips(page, "#heat svg > rect");
  expect(texts.some((t) => t.endsWith("1h 0mestimatedStarfall Tacticsmost played"))).toBe(true);
  expect(texts.some((t) => t.includes("played, ~20m estimated"))).toBe(true);
  expect(texts.some((t) => t.includes("No play"))).toBe(true);
});

test("a bar without play shows only its date", async ({ page }) => {
  await open(page, { data: data((d) => only(d, [row("steam", "900001", "Starfall Tactics", -1, 60)])) });
  const texts = await tips(page, "#daily .bar-hit:not([tabindex])");
  expect(texts[0]).not.toContain("most played");
});

test("a hidden panel draws at a default width", async ({ page }) => {
  await open(page);
  await page.evaluate(() => { document.querySelector(".wrap").style.display = "none"; });
  await page.clock.runFor(200);
  await expect(page.locator("#daily svg")).toHaveAttribute("viewBox", "0 0 600 240");
});

test("a narrow window packs the calendar tighter", async ({ page }) => {
  await page.setViewportSize({ width: 420, height: 900 });
  await open(page);
  const cells = page.locator("#heat svg > rect");
  const [a, b] = await cells.evaluateAll((els) => els.slice(0, 2).map((e) => +e.getAttribute("y")));
  const size = +(await cells.first().getAttribute("height"));
  expect(b - a - size).toBe(2);
});

test("a double click on a game leaves its dialog open", async ({ page }) => {
  await open(page);
  await page.locator("#library .tile").first().dblclick();
  await expect(page.locator("#modal")).toBeVisible();
  await noErrors(page);
});

test("two games opened before their details load show the later one", async ({ page }) => {
  await open(page);
  await page.evaluate(() => { const t = document.querySelectorAll("#library .tile"); t[0].click(); t[1].click(); });
  await expect(page.locator("#modal h2")).toHaveText(await page.locator("#library .tile .t").nth(1).textContent());
  await noErrors(page);
});

test("filters clicked before data arrives do nothing", async ({ page }) => {
  await open(page, { fail: { summary: true } });
  await page.click('#f-platform button:text-is("Steam")');
  await expect(page.locator("#kpis .kpi")).toHaveCount(0);
  await noErrors(page);
});
