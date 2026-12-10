import { DEMO, calls, data, expect, noErrors, open, test } from "./fixtures.mjs";

const T = DEMO.generated_at;

test("Sync now asks for a sync, then reloads after 12 seconds", async ({ page }) => {
  await open(page);
  const button = page.locator("#refresh");
  await button.click();
  await expect(button).toBeDisabled();
  await expect(button).toHaveText("Syncing…");
  expect((await calls(page, "sync")).length).toBe(1);
  await page.clock.runFor(12000);
  await expect(button).toBeEnabled();
  await expect(button).toHaveText("Sync now");
  expect((await calls(page, "summary")).length).toBe(2);
});

test("Sync now still recovers when the sync request fails", async ({ page }) => {
  await open(page, { fail: { sync: true } });
  await page.click("#refresh");
  await page.clock.runFor(12000);
  await expect(page.locator("#refresh")).toHaveText("Sync now");
  await noErrors(page);
});

test("summary refreshes every minute and everything every five minutes", async ({ page }) => {
  await open(page);
  await page.clock.runFor(60000);
  await expect.poll(async () => (await calls(page, "summary")).length).toBe(2);
  await page.clock.runFor(240000);
  await expect.poll(async () => (await calls(page, "games")).length).toBe(2);
  // A failed minute refresh keeps the page as it was.
  await page.evaluate(() => { window.__GL__.fail.summary = true; });
  await page.clock.runFor(60000);
  await expect(page.locator("#hero h2")).toHaveText("Starfall Tactics");
});

test("an integration that is not loaded shows an error instead of the dashboard", async ({ page }) => {
  await open(page, { fail: { summary: true } });
  await expect(page.locator("#sync .err")).toHaveText("GameLedger is not loaded. Check Settings → Devices & services.");
  await expect(page.locator("#sync .dot")).toHaveClass(/bad/);
});

test("no connected accounts shows setup help", async ({ page }) => {
  const none = data((d) => {
    d.summary.configured = { steam: false, xbox: false, epic: false };
    d.summary.profiles = {};
    d.summary.status = {};
    d.summary.live = [];
    d.summary.last = null;
    d.summary.tracking_since = null;
    d.summary.estimates = null;
    d.games = []; d.daily = { 371: [], 9200: [] }; d.sessions = { 371: [], 9200: [] }; d.timeline = []; d.recent = [];
  });
  await open(page, { data: none });
  await expect(page.locator("#hero h2")).toHaveText("Connect your accounts");
  await expect(page.locator('#f-platform button[data-v="epic"]')).toBeHidden();
  await expect(page.locator("#sync")).toContainText("Waiting for first sync");
  await expect(page.locator("#daily .empty")).toHaveText("Play time appears after the first sync.");
  await expect(page.locator("#achchart .empty")).toBeVisible();
  await expect(page.locator("#tod .empty")).toContainText("the first sync");
  await expect(page.locator("#top .empty")).toHaveText("No play time yet.");
  await expect(page.locator("#kpis .kpi").nth(5)).toContainText("Xbox not connected");
  await page.click('#f-range button:text-is("All")');
  await expect(page.locator("#daily .empty")).toBeVisible();
  await noErrors(page);
});

test("connected accounts with no play yet", async ({ page }) => {
  const fresh = data((d) => {
    d.summary.live = []; d.summary.last = null; d.summary.idle = null;
    d.summary.estimates = { undated: { steam: 10 }, replay_years: [] };
    d.daily = { 371: [], 9200: [] }; d.sessions = { 371: [], 9200: [] };
    d.games = d.games.map((g) => ({ ...g, minutes: 0 }));
  });
  await open(page, { data: fresh });
  await expect(page.locator("#hero .eyebrow")).toHaveText("No games yet");
  await expect(page.locator("#hero h2")).toHaveText("Waiting for first sync");
  await expect(page.locator("#daily .empty")).toHaveText("No play time recorded or estimated in this range.");
  await expect(page.locator("#top .empty")).toHaveText("No play time yet.");
  await page.click('#f-top button:text-is("This range")');
  await expect(page.locator("#top .empty")).toHaveText("Nothing tracked in this range yet. Try Lifetime.");
  await expect(page.locator("#tod .empty")).toContainText("tracked sessions, which started on");
  await page.click('#f-range button:text-is("All")');
  await expect(page.locator("#kpis .kpi").first()).toContainText("0 h");
});

test("sync status: one issue, all issues, actions and the not-configured sources", async ({ page }) => {
  const now = T;
  const issue = (action) => ({ ok: false, error: "rate limited", action, last_ok: 0 });
  const one = data((d) => {
    d.summary.status = { steam_presence: { ok: true, last_ok: now - 30 }, xbox_titles: issue("reauth"),
      epic: { ok: false, error: "not configured" }, steam_library: issue("steam_private") };
  });
  await open(page, { data: one });
  await expect(page.locator("#sync .dot")).toHaveClass(/warn/);
  await expect(page.locator("#sync")).toContainText("2 sync issues");
  await expect(page.locator("#sync")).toHaveAttribute("title", /xbox titles: rate limited/);
  await expect(page.locator("#action .action")).toHaveCount(2);
  await expect(page.locator("#action")).toContainText("Reconfigure");
  const all = data((d) => { d.summary.status = { epic: issue("mystery_action") }; });
  await page.evaluate((x) => { window.__GL__.data = x; }, all);
  await page.clock.runFor(60000);
  await expect(page.locator("#sync .dot")).toHaveClass(/bad/);
  await expect(page.locator("#sync")).toContainText("1 sync issue");
  await expect(page.locator("#action")).toHaveText("mystery_action");
  const healthy = data((d) => { d.summary.status = { steam_presence: { ok: true, last_ok: now - 7200 } }; });
  await page.evaluate((x) => { window.__GL__.data = x; }, healthy);
  await page.clock.runFor(60000);
  await expect(page.locator("#sync")).toContainText("Synced 2 h ago");
  await expect(page.locator("#sync")).toHaveAttribute("title", "All sources healthy");
  await expect(page.locator("#action")).toBeHidden();
});

test("hero: idle game, last played game, unknown game and missing images", async ({ page }) => {
  const last = DEMO.games.find((g) => g.id === "1A2B3C4D");
  const idle = data((d) => {
    d.summary.live = [];
    d.summary.last = { platform: "steam", game_id: "900001", name: "Starfall Tactics", last_played: T - 600 };
    d.summary.idle = { game_id: "900001", name: "Starfall Tactics", since: T - 1500 };
    d.summary.now = T;
    const g = d.games.find((x) => x.id === "900001");
    g.hero = ["http://img.test/hero.png"];
    g.cover = ["http://img.test/bad-1.png", "http://img.test/cover.png"];
    d.summary.profiles.steam.avatar_url = "http://img.test/bad-avatar.png";
    d.summary.profiles.xbox.score = 0;
    d.summary.profiles.epic.name = "";
    d.games.find((x) => x.id === "1A2B3C4D").cover = ["http://img.test/bad-a.png", "http://img.test/bad-b.png"];
  });
  await open(page, { data: idle });
  await expect(page.locator("#hero .eyebrow")).toHaveText("Open but idle · not counted");
  await expect(page.locator("#hero .hero-meta")).toContainText("idle 25m");
  await expect(page.locator("#hero .hero-bg")).toHaveCount(1);
  await expect(page.locator("#ambient")).toHaveClass(/on/);
  await expect(page.locator("#hero .hero-cover img")).toHaveAttribute("src", "http://img.test/cover.png");
  await expect(page.locator(".prof img").first()).toHaveCSS("visibility", "hidden");
  await expect(page.locator(".prof").nth(1)).toContainText("Xbox");
  await expect(page.locator(".prof").nth(2)).toContainText("Level 214");
  await expect(page.locator(".prof").nth(3)).toContainText("Epic");
  await page.clock.runFor(60000); // same artwork again: the ambient background is kept
  await expect(page.locator("#ambient")).toHaveClass(/on/);

  const lastPlayed = data((d) => {
    d.summary.live = []; d.summary.idle = null;
    d.summary.last = { platform: "xbox", game_id: last.id, name: "", last_played: T - 3 * 86400 };
  });
  await page.evaluate((x) => { window.__GL__.data = x; }, lastPlayed);
  await page.clock.runFor(60000);
  await expect(page.locator("#hero .eyebrow")).toHaveText("Last played");
  await expect(page.locator("#hero h2")).toHaveText(last.name);
  await expect(page.locator("#hero .hero-meta")).toContainText("3 d ago");
  await expect(page.locator("#hero .fallback")).toHaveText(last.name);
  await expect(page.locator("#ambient")).not.toHaveClass(/on/);

  const unknown = data((d) => {
    d.summary.live = []; d.summary.idle = null;
    d.summary.last = { platform: "epic", game_id: "nope", name: "", last_played: 0 };
  });
  await page.evaluate((x) => { window.__GL__.data = x; }, unknown);
  await page.clock.runFor(60000);
  await expect(page.locator("#hero h2")).toHaveText("Unknown game");
  await noErrors(page);
});

test("narrow layout shows the menu button, which opens the Home Assistant sidebar", async ({ page }) => {
  await open(page, { narrow: true, hassFirst: true });
  const menu = page.locator("#menu");
  await expect(menu).toBeVisible();
  await page.evaluate(() => { window.toggled = 0; document.addEventListener("hass-toggle-menu", () => window.toggled++); });
  await menu.click();
  expect(await page.evaluate(() => window.toggled)).toBe(1);
  await page.evaluate(() => { window.panel.narrow = false; });
  await expect(menu).toBeHidden();
  // Moving the panel in the page keeps its state and does not start it twice.
  await page.evaluate(() => { const p = window.panel; p.remove(); document.body.append(p); });
  expect((await calls(page, "summary")).length).toBe(1);
});

test("narrow is remembered when it is set before the panel is attached", async ({ page }) => {
  await open(page, { mount: false });
  await page.evaluate(async () => {
    await customElements.whenDefined("game-ledger-panel");
    const p = document.createElement("game-ledger-panel");
    p.narrow = true;
    document.body.append(p);
    p.hass = window.hass;
  });
  await expect(page.locator("#menu")).toBeVisible();
});

test("properties set before the panel's code loads still apply", async ({ page }) => {
  await open(page, { mount: false });
  await page.evaluate(() => {
    // An element made in a document without a window is never upgraded until it joins this one.
    const p = document.implementation.createHTMLDocument().createElement("game-ledger-panel");
    p.narrow = true;
    p.hass = window.hass;
    document.body.append(document.adoptNode(p));
  });
  await expect(page.locator("#menu")).toBeVisible();
  await expect(page.locator("#kpis .kpi").first()).toBeVisible();
});

test("tooltips follow the pointer and keyboard focus on every chart", async ({ page }) => {
  await open(page);
  const tip = page.locator("#tip");
  // Charts are redrawn whole (on resize and data changes), so a cell can be swapped out mid-hover: retry until the tip shows.
  const hover = async (loc) => {
    await expect(async () => {
      await loc.hover({ force: true, timeout: 2000 });
      await expect(tip).toHaveClass(/on/, { timeout: 1000 });
    }).toPass({ timeout: 15000 });
    await page.mouse.move(1, 1);
  };
  await hover(page.locator("#daily .bar-hit[tabindex='0']").last());
  await expect(page.locator("#tip")).not.toHaveClass(/on/);
  await page.locator("#daily .bar-hit[tabindex='0']").first().focus();
  await expect(tip).toHaveClass(/on/);
  await page.locator("#daily .bar-hit[tabindex='0']").first().blur();
  await expect(tip).not.toHaveClass(/on/);
  await page.locator("#achchart svg").hover({ position: { x: 300, y: 100 } });
  await expect(tip).toHaveClass(/on/);
  await page.mouse.move(1, 1);
  await hover(page.locator("#heat rect[fill='#1d2029']").first());
  await hover(page.locator("#heat rect:not([fill='#1d2029'])").last());
  const cell = page.locator("#tod .cell[tabindex='0']").first();
  await hover(cell);
  await hover(page.locator("#tod .cell:not([tabindex])").first());
  await cell.focus();
  await expect(tip).toHaveClass(/on/);
  await cell.blur();
  await hover(page.locator("#top .hbar").first());
  // Near the right and top edges the tooltip flips to stay on screen.
  await page.mouse.move(1270, 4);
  await page.locator("#heat rect").last().dispatchEvent("pointermove", { clientX: 1275, clientY: 2 });
  await expect(tip).toHaveClass(/on/);
  await noErrors(page);
});

test("charts redraw when the page is resized", async ({ page }) => {
  await open(page);
  const width = async () => page.locator("#daily svg").getAttribute("viewBox");
  const before = await width();
  await page.setViewportSize({ width: 800, height: 900 });
  await page.clock.runFor(200);
  await expect.poll(width).not.toBe(before);
});

test("an empty resize before data arrives is ignored", async ({ page }) => {
  await open(page, { fail: { summary: true } });
  await page.setViewportSize({ width: 700, height: 900 });
  await page.clock.runFor(200);
  await noErrors(page);
});

