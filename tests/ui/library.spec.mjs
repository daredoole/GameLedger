// The library: show filters, status and genre, grid or list, and endless scrolling for long libraries.
import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const tiles = (page) => page.locator("#library > button");
const names = (page) => page.locator("#library > button .t");
const zed = (minutes, unl, tot, extra = {}) => ({
  platform: "steam", minutes, ach_unlocked: unl, ach_total: tot, last_played: minutes ? 1796680800 : null,
  cover: [], hero: [], devices: [], status: null, genres: [], ...extra,
});
const library = data((d) => {
  d.games.push(
    zed(0, 0, 10, { id: "70001", name: "Zed Never" }),
    zed(30, 0, 0, { id: "70002", name: "Zed Short" }),
    zed(300, 9, 10, { id: "70003", name: "Zed Nearly" }),
    zed(600, 10, 10, { id: "70004", name: "Zed Done", status: "completed" }),
    zed(120, 2, 10, { id: "70005", name: "Zed Playing", status: "playing", genres: ["Puzzle", "Strategy"] }),
  );
  for (const g of d.games.slice(-5)) d.game[`steam/${g.id}`] = { game: g, achievements: [], daily: [], sessions: [], friends: [] };
});

test("show, status and genre filters narrow the library, and an empty result can be cleared", async ({ page }) => {
  // Xbox lists only games played, even with no minutes or achievements recorded: played, never "never played".
  const withXbox = data((d) => {
    d.games.push(...structuredClone(library.games.filter((g) => g.name.startsWith("Zed"))));
    d.games.push(zed(0, 0, 0, { platform: "xbox", id: "ZEDXB", name: "Zed Xbox" }));
    // Zed Playing is in the Xbox backlog too: each platform keeps its own status.
    d.games.push(zed(0, 0, 0, { platform: "xbox", id: "ZEDPX", name: "Zed Playing", status: "backlog" }));
  });
  await open(page, { data: withXbox });
  await page.fill("#q", "zed");
  await page.selectOption("#sort", "name");
  await expect(names(page)).toHaveText(["Zed Done", "Zed Nearly", "Zed Playing", "Zed Short", "Zed Xbox"]); // played only
  const shows = { all: 6, never: ["Zed Never"], short: ["Zed Short"], nearly: ["Zed Nearly"], done: ["Zed Done"] };
  for (const [show, expected] of Object.entries(shows)) {
    await page.selectOption("#show", show);
    if (typeof expected === "number") await expect(tiles(page)).toHaveCount(expected);
    else await expect(names(page)).toHaveText(expected);
  }

  await page.selectOption("#show", "all");
  await expect(page.locator("#status option")).toHaveText(["Any status", "Playing", "Backlog", "Beaten", "100%", "Dropped", "Wishlist", "No status"]);
  await page.selectOption("#status", "playing");
  await expect(names(page)).toHaveText(["Zed Playing"]);
  await expect(tiles(page).locator(".lp")).toHaveText(/^Playing · 20% · /);
  await page.selectOption("#status", "none");
  await expect(names(page)).toHaveText(["Zed Nearly", "Zed Never", "Zed Short", "Zed Xbox"]);
  await page.selectOption("#status", "backlog");
  await expect(names(page)).toHaveText(["Zed Playing"]);
  await expect(tiles(page).locator(".lp")).toHaveText(/^Playing · /); // the most-played platform's status shows
  await page.selectOption("#status", "");

  // Genres come from the games whose store details are known: the demo's and the Puzzle game here.
  const genre = page.locator("#genre");
  await expect(genre.locator("option")).toHaveText(["Any genre", "Indie", "Puzzle", "Racing", "Strategy"]);
  await genre.selectOption("Strategy");
  await expect(names(page)).toHaveText(["Zed Playing"]);
  await page.fill("#q", "");
  await expect(names(page)).toHaveText(["Starfall Tactics", "Zed Playing"]);

  // Nothing left to show: say so, and offer to clear every filter.
  await page.fill("#q", "no such game");
  await expect(page.locator(".lib-empty")).toContainText("No games match these filters.");
  await expect(page.locator("#lib-count")).toHaveText(/^0 of \d+$/);
  await page.click(".lib-empty button");
  await expect(page.locator("#q")).toHaveValue("");
  await expect(page.locator("#show")).toHaveValue("all");
  await expect(genre).toHaveValue("");
  await expect(page.locator("#lib-count")).not.toContainText(" of ");
  await noErrors(page);
});

test("a chosen genre that no longer appears is let go, and no genres means no genre filter", async ({ page }) => {
  // The puzzle game on Xbox too, with a genre in common: listed once.
  const both = data((d) => {
    d.games.push(...structuredClone(library.games.slice(-5)));
    d.games.push(zed(0, 0, 0, { platform: "xbox", id: "ZEDX", name: "Zed Playing", genres: ["Puzzle"] }));
  });
  await open(page, { data: both });
  await expect(page.locator("#genre option")).toHaveText(["Any genre", "Indie", "Puzzle", "Racing", "Strategy"]);
  await page.locator("#genre").selectOption("Racing"); // only on Xbox
  await expect(names(page)).toHaveText(["Velocity Circuit"]);
  await page.click('#f-platform button:text-is("Steam")');
  await expect(page.locator("#genre")).toHaveValue("");
  await expect(page.locator("#genre option")).toHaveText(["Any genre", "Indie", "Puzzle", "Strategy"]);
  await expect(tiles(page).first()).toBeVisible();

  const none = data((d) => { for (const g of d.games) delete g.genres; });
  await open(page, { data: none });
  await expect(page.locator("#genre")).toBeHidden();
  await noErrors(page);
});

test("list view: a row per game with its numbers, remembered, and opens the game", async ({ page }) => {
  await open(page, { data: library });
  await page.fill("#q", "zed playing");
  await page.click('#view button:text-is("List")');
  await expect(page.locator('#view button:text-is("List")')).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#library")).toHaveClass(/as-list/);
  const row = page.locator("#library .lrow");
  await expect(row).toHaveCount(1);
  await expect(row.locator(".t")).toHaveText("Zed Playing");
  await expect(row.locator(".badge")).toHaveText("Steam");
  await expect(row.locator(".lh")).toHaveText("2 h");
  await expect(row.locator(".lc")).toHaveText("20%");
  await expect(row.locator(".ls")).toHaveText("Playing");
  await row.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#modal h2")).toHaveText("Zed Playing");
  await page.keyboard.press("Escape");

  // Remembered on the next visit; games never played or without achievements say so.
  await open(page, { data: library });
  await expect(page.locator("#library")).toHaveClass(/as-list/);
  await page.selectOption("#show", "all");
  await page.fill("#q", "zed short");
  await expect(page.locator(".lrow .lc")).toHaveText("—");
  await page.fill("#q", "zed never");
  await expect(page.locator(".lrow .lh")).toHaveText("Not played");
  await expect(page.locator(".lrow .lp")).toHaveText("never played");
  await expect(page.locator(".lrow .ls")).toHaveText("");
  await page.click('#view button:text-is("Grid")');
  await expect(page.locator("#library")).not.toHaveClass(/as-list/);
  await expect(page.locator("#library .tile")).toHaveCount(1);
  const group = await page.locator("#view").boundingBox();
  await page.mouse.click(group.x + group.width - 1.5, group.y + group.height / 2); // the group's padding, not a button
  await expect(page.locator("#library .tile")).toHaveCount(1);
  await noErrors(page);
});

test("long libraries load more as you scroll, and keep what is loaded when re-sorted", async ({ page }) => {
  const big = data((d) => {
    for (let i = 0; i < 300; i++) d.games.push(zed(60 + i, 0, 0, { id: String(600000 + i), name: `Long Game ${String(i).padStart(3, "0")}` }));
  });
  await open(page, { data: big });
  await expect(tiles(page)).toHaveCount(60);
  await page.locator("#more").scrollIntoViewIfNeeded();
  await expect(tiles(page)).toHaveCount(120);
  await page.selectOption("#sort", "name"); // a new order keeps the 120 already shown
  await expect(tiles(page)).toHaveCount(120);
  const more = page.locator("#more");
  await expect.poll(async () => {
    if (await more.isVisible()) await more.scrollIntoViewIfNeeded();
    return tiles(page).count();
  }, { timeout: 20000 }).toBe(312); // every game
  await expect(page.locator("#more")).toBeHidden();
  await page.mouse.wheel(0, 20000); // the end of the page: nothing more to load
  await expect(tiles(page)).toHaveCount(312);
  await noErrors(page);
});

test("a full or blocked storage never stops the view, filters or theme from changing", async ({ page }) => {
  await page.addInitScript(() => {
    Storage.prototype.setItem = () => { throw new DOMException("Storage is full", "QuotaExceededError"); };
  });
  await open(page, { data: library });
  await page.click('#view button:text-is("List")');
  await expect(page.locator("#library")).toHaveClass(/as-list/);
  await page.click('#f-range button:text-is("All")');
  await expect(page.locator('#f-range button:text-is("All")')).toHaveAttribute("aria-pressed", "true");
  expect(await page.evaluate(() => localStorage.getItem("gsView"))).toBeNull(); // nothing saved, nothing broken
  await noErrors(page);
});

test("show more loads the next games by keyboard or pointer", async ({ page }) => {
  // No endless loading here, so the button alone decides what loads.
  await page.addInitScript(() => { window.IntersectionObserver = class { observe() {} unobserve() {} }; });
  const big = data((d) => {
    for (let i = 0; i < 100; i++) d.games.push(zed(60 + i, 0, 0, { id: String(600000 + i), name: `Long Game ${String(i).padStart(3, "0")}` }));
  });
  await open(page, { data: big });
  await expect(tiles(page)).toHaveCount(60);
  await page.locator("#more").focus();
  await page.keyboard.press("Enter");
  await expect(tiles(page)).toHaveCount(112);
  await expect(page.locator("#more")).toBeHidden();
  await page.fill("#q", "long game"); // a new search starts again from the first 60
  await expect(tiles(page)).toHaveCount(60);
  await page.click("#more");
  await expect(tiles(page)).toHaveCount(100);
  await noErrors(page);
});

test("game pages follow the filtered list and leave one way back to the selected row", async ({ page }) => {
  await open(page, { route: "" });
  await page.click('#f-platform button:text-is("Steam")');
  await page.selectOption("#sort", "name");
  await page.click('#view button:text-is("List")');
  const order = await names(page).allTextContents();
  expect(order.length).toBeGreaterThan(2);
  await tiles(page).first().press("Enter");
  const modal = page.locator("#modal");
  const prev = modal.locator(".step-prev"), next = modal.locator(".step-next");
  await expect(prev).toBeDisabled();
  for (const [i, name] of order.entries()) {
    if (i) await next.press("Enter");
    await expect(modal.locator("h2")).toHaveText(name);
    await expect(modal.locator(".library-step span")).toHaveText((i + 1) + " / " + order.length);
    if (i) await expect(i === order.length - 1 ? prev : next).toBeFocused();
  }
  await expect(next).toBeDisabled();
  await prev.press("Enter");
  await expect(modal.locator("h2")).toHaveText(order.at(-2));
  expect(await page.evaluate(() => window.navigations.map(n => n.replace))).toEqual([false, ...order.map(() => true)]);
  const bar = modal.locator(".game-bar");
  await bar.getByRole("button", { name: "Achievements", exact: true }).click();
  await expect(modal.locator('.m-body > div[tabindex="-1"]')).toBeFocused();
  await expect(bar).toBeInViewport();
  await bar.getByRole("button", { name: "Your notes" }).click();
  await expect(modal.locator(".your-notes")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect.poll(() => page.evaluate(() => window.navigations.at(-1))).toEqual({ back: true, path: "" });
  await expect(tiles(page).first()).toBeFocused();
  await expect(names(page)).toHaveText(order);
  await noErrors(page);
});

test("a single result keeps its details at phone width even without artwork", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 680 });
  await open(page, { data: library });
  await page.fill("#q", "zed playing");
  await expect(tiles(page)).toHaveCount(1);
  await expect(tiles(page).locator(".fallback")).toBeVisible();
  await page.click('#view button:text-is("List")');
  await expect(tiles(page).locator(".lc")).toHaveText("20%");
  await expect(tiles(page).locator(".ls")).toHaveText("Playing");
  await tiles(page).click();
  await expect(page.locator("#modal h2")).toHaveText("Zed Playing");
  await expect(page.locator("#modal .library-step")).toHaveCount(0);
  await expect(page.locator("#modal .game-bar .jump")).toHaveCount(1);
  for (const area of ["#library", "#modal .game-detail", "#modal .game-bar"]) {
    expect(await page.locator(area).evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  }
  await noErrors(page);
});

const libraryTab = (page) => page.locator('.jumps [aria-controls="collection"]');
const down = (page) => page.keyboard.press("ArrowDown");

test("TV mode follows the visible library rows, including a short last row and list view", async ({ page }) => {
  await open(page, { views: true, data: library });
  await page.click("#television");
  await libraryTab(page).click();
  await page.keyboard.press("ArrowUp");
  await expect(libraryTab(page)).toBeFocused();
  await page.keyboard.press("Enter");
  await down(page);
  await expect(tiles(page).first()).toBeFocused();
  await page.keyboard.press("ArrowRight");
  const second = tiles(page).nth(1);
  await expect(second).toBeFocused();
  await down(page);
  const cell = () => page.evaluate(() => {
    const { left, top } = document.activeElement.getBoundingClientRect();
    return [left, top + scrollY];
  });
  const [x, y] = await cell();
  await page.keyboard.press("ArrowUp");
  await expect(second).toBeFocused();
  const [firstX, firstY] = await cell();
  expect(x).toBeCloseTo(firstX, 0);
  expect(y).toBeGreaterThan(firstY);
  await page.keyboard.press("ArrowLeft");
  await expect(tiles(page).first()).toBeFocused();
  await page.keyboard.press("ArrowUp");
  await expect(page.locator("#library-tools")).toBeFocused();

  await page.keyboard.press("Enter");
  await page.getByText("Compact covers").click();
  await page.keyboard.press("Escape");
  await second.focus();
  const [compactX, compactY] = await cell();
  await down(page);
  const [nextX, nextY] = await cell();
  expect(nextX).toBeCloseTo(compactX, 0);
  expect(nextY).toBeGreaterThan(compactY);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.selectOption("#show", "all");
  await page.fill("#q", "zed");
  await expect(tiles(page)).toHaveCount(5);
  await second.focus();
  await down(page);
  await expect(tiles(page).nth(3)).toBeFocused();
  await down(page);
  await expect(tiles(page).last()).toBeFocused();
  await down(page);
  await page.keyboard.press("ArrowRight");
  await expect(tiles(page).last()).toBeFocused();
  await page.click('#view button[data-v="list"]');
  await second.focus();
  await down(page);
  await expect(tiles(page).nth(2)).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#modal")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(tiles(page).nth(2)).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(libraryTab(page)).toBeFocused();
  await noErrors(page);
});

test("a TV controller crosses a lazy-loaded row without rendering the whole library", async ({ page }) => {
  await page.addInitScript(() => {
    window.IntersectionObserver = class { observe() {} unobserve() {} };
    Object.defineProperty(navigator, "getGamepads", { value: () => [window.pad] });
  });
  await open(page, { views: true, data: data((d) => {
    for (let i = d.games.length; i < 10000; i++) d.games.push(zed(90, 0, 0, { id: "long" + i, name: "Game " + i }));
  }) });
  await page.click("#television");
  await libraryTab(page).click();
  await expect(tiles(page)).toHaveCount(60);
  await tiles(page).nth(59).focus();
  const columns = await tiles(page).evaluateAll((rows) => rows.findIndex((row) => row.offsetTop !== rows[0].offsetTop));
  expect(columns).toBeGreaterThan(1);
  await page.evaluate(() => { window.pad = { buttons: [], axes: [0, 1] }; });
  await page.clock.runFor(150);
  await page.evaluate(() => { window.pad = null; });
  await expect(tiles(page)).toHaveCount(120);
  await expect(tiles(page).nth(59 + columns)).toBeFocused();
  await page.keyboard.press("ArrowUp");
  await expect(tiles(page).nth(59)).toBeFocused();
  await noErrors(page);
});

test("TV mode stays usable when a platform has no games yet", async ({ page }) => {
  await open(page, { data: data((d) => { d.games = d.games.filter((g) => g.platform !== "xbox"); }) });
  await page.click("#television");
  await page.click('#f-platform button[data-v="xbox"]');
  await libraryTab(page).click();
  await expect(tiles(page)).toHaveCount(0);
  await down(page);
  await expect(page.locator("#library-tools")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.locator("#find")).toBeFocused();
  await noErrors(page);
});
