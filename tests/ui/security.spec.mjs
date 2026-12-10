// Everything the panel shows comes from Steam, Xbox and Epic: game names, achievement text, image URLs.
// None of it may run script, inject markup or styles, or reach another host.
import { data, expect, open, test } from "./fixtures.mjs";

const XSS = '<img src=x onerror="window.pwned=1"><script>window.pwned=1</script>';
const CSS_BREAK = 'http://img.test/a.png"); background-image: url("http://evil.test/css';

test("hostile text and URLs from the game services are shown as text and never executed", async ({ page }) => {
  const evil = [];
  await page.route("http://evil.test/**", (route) => { evil.push(route.request().url()); route.fulfill({ body: "" }); });
  const hostile = data((d) => {
    const g = d.games.find((x) => x.id === "900001");
    g.name = XSS;
    g.hero = [CSS_BREAK];
    g.cover = ["javascript:window.pwned=1", "http://evil.test/cover.png"];
    d.summary.live[0].name = XSS;
    d.summary.profiles.steam.name = XSS;
    d.summary.profiles.steam.avatar_url = "javascript:window.pwned=1";
    d.summary.status = { epic: { ok: false, error: XSS, action: XSS } };
    d.recent[0].name = XSS;
    d.recent[0].description = XSS;
    d.recent[0].game = XSS;
    d.recent[0].icon_url = "javascript:window.pwned=1";
    const det = d.game["steam/900001"];
    det.game = { ...det.game, name: XSS, hero: [CSS_BREAK] };
    det.achievements[0] = { ...det.achievements[0], name: XSS, description: XSS };
  });
  await open(page, { data: hostile });
  await expect(page.locator("#hero h2")).toHaveText(XSS);
  await expect(page.locator(".prof b").first()).toHaveText(XSS);
  await expect(page.locator("#action")).toHaveText(XSS);
  await expect(page.locator("#recent .ach b").first()).toHaveText(XSS);
  await page.locator("#hero .hero-main").click();
  await expect(page.locator("#modal h2")).toHaveText(XSS);
  await page.waitForTimeout(300);

  expect(await page.evaluate(() => window.pwned)).toBeUndefined();
  // Only the harness's own script exists; no injected elements.
  expect(await page.locator("game-ledger-panel script, game-ledger-panel img[src='x']").count()).toBe(0);
  // A URL that tries to close the CSS string stays one quoted URL.
  for (const sel of ["#hero .hero-bg", "#modal .m-hero"]) {
    const bg = await page.locator(sel).evaluate((el) => el.style.backgroundImage);
    expect(bg.startsWith('url("http://img.test/a.png\\"); background-image: url(\\"http://evil.test/css")')).toBe(true);
  }
  expect(evil.filter((u) => u.includes("/css"))).toEqual([]);
});

test("the panel only talks to Home Assistant through the websocket connection", async ({ page }) => {
  const requests = [];
  page.on("request", (r) => requests.push(new URL(r.url()).host));
  await open(page);
  await page.locator("#library .tile").first().click();
  await expect(page.locator("#modal")).toBeVisible();
  expect(new Set(requests.filter((h) => h !== "ledger.test" && h !== "img.test"))).toEqual(new Set());
});

test("hostile friend, store and news text stays inert, and unsafe links are never made", async ({ page }) => {
  const hostile = data((d) => {
    d.friends[0].name = XSS;
    d.friends[0].game_name = XSS;
    const f = d.friend["steam/76500000000000001"];
    f.friend.name = XSS;
    f.shared[0].name = XSS;
    f.theirs[0].name = XSS;
    const det = d.details["steam/900001"];
    det.details.description = XSS;
    det.details.developers = [XSS];
    det.details.genres = [XSS];
    det.details.store_url = "javascript:window.pwned=1";
    det.details.website = "data:text/html,<script>window.pwned=1</script>";
    det.details.score_url = "javascript:window.pwned=1";
    det.details.screenshots = [{ thumb: "javascript:window.pwned=1", full: CSS_BREAK }];
    det.news = [{ id: "1", title: XSS, excerpt: XSS, url: "javascript:window.pwned=1", patch: true, date: null }];
    d.game["steam/900001"].friends[0].name = XSS;
    // A game whose id is not a number never becomes a launcher or store link.
    const steam = d.games.find((g) => g.id === "900001");
    d.games.push({ ...steam, id: "1/../../run", name: "Odd id" });
    d.game["steam/1/../../run"] = { game: d.games.at(-1), achievements: [], daily: [], sessions: [] };
  });
  await open(page, { data: hostile });
  await expect(page.locator("#friends .friend b").first()).toHaveText(XSS);
  await page.locator("#friends .friend").first().click();
  await expect(page.locator("#modal h2")).toHaveText(XSS);
  await page.keyboard.press("Escape");
  await page.locator("#library .tile", { hasText: "Starfall" }).click();
  await expect(page.locator("#modal .desc")).toHaveText(XSS);
  await expect(page.locator("#modal .news-item b")).toHaveText(XSS);
  await page.locator("#modal .shot").click();
  await page.waitForTimeout(300);
  expect(await page.evaluate(() => window.pwned)).toBeUndefined();
  const hrefs = await page.locator("game-ledger-panel a").evaluateAll((as) => as.map((a) => a.getAttribute("href")));
  // Links leave over https; the only others are launcher links built from a numeric id.
  expect(hrefs.every((h) => h.startsWith("https://") || /^steam:\/\/run\/\d+$/.test(h))).toBe(true);
  expect(await page.locator("game-ledger-panel script, game-ledger-panel img[src='x']").count()).toBe(0);
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await page.fill("#q", "odd id");
  await page.locator("#library .tile", { hasText: "Odd id" }).click();
  await expect(page.locator("#modal h2")).toHaveText("Odd id");
  await expect(page.locator("#modal .m-actions a:visible")).toHaveCount(0);
});
