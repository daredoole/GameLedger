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
