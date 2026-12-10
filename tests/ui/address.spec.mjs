// Every game's details have an address in Home Assistant, so the back button and shared links work.
import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const dialog = (page) => page.locator("#modal");
const navigations = (page) => page.evaluate(() => window.navigations);
const route = (page, path) => page.evaluate((p) => window.routeTo(p), path);
const tile = (page, name) => page.locator("#library .tile", { hasText: name });
const title = (page) => dialog(page).locator("h2");

// Neon Drift on Steam and on Xbox: one tile, two platforms in the dialog.
const both = () =>
  data((d) => {
    const steam = d.games.find((g) => g.id === "900002");
    d.games.push({ ...steam, platform: "xbox", id: "NE/ON", minutes: undefined, cover: [], hero: [], ach_total: 0, ach_unlocked: 0, score_total: 0 });
    d.game["xbox/NE/ON"] = { game: d.games.at(-1), achievements: [], daily: [], sessions: [] };
  });

test("opening a game gives it an address; closing steps back", async ({ page }) => {
  await open(page, { route: "" });
  await tile(page, "Starfall Tactics").click();
  await expect(title(page)).toHaveText("Starfall Tactics");
  expect(await navigations(page)).toEqual([{ path: "/game/steam/900001", replace: false }]);
  await page.keyboard.press("Escape");
  await expect(dialog(page)).toBeHidden();
  await expect.poll(() => navigations(page)).toEqual([{ path: "/game/steam/900001", replace: false }, { back: true, path: "" }]);
  await noErrors(page);
});

test("switching platform in the dialog replaces the address; ids are encoded", async ({ page }) => {
  await open(page, { route: "", data: both() });
  await page.fill("#q", "neon drift");
  await tile(page, "Neon Drift").click();
  await dialog(page).locator(".m-head .badge").nth(1).click();
  await expect(dialog(page).locator(".m-stats")).toContainText("lifetime on Xbox");
  expect(await navigations(page)).toEqual([
    { path: "/game/steam/900002", replace: false },
    { path: "/game/xbox/NE%2FON", replace: true },
  ]);
  await dialog(page).getByRole("button", { name: "Close" }).click();
  await expect.poll(async () => (await navigations(page)).at(-1)).toEqual({ back: true, path: "" });
  await noErrors(page);
});

test("a shared address opens its game once the page has loaded, and closing leaves no back step", async ({ page }) => {
  await open(page, { route: "/game/xbox/NE%2FON", data: both() });
  await expect(title(page)).toHaveText("Neon Drift");
  await expect(dialog(page).locator(".m-stats")).toContainText("lifetime on Xbox");
  expect(await navigations(page)).toEqual([]);
  await page.keyboard.press("Escape");
  await expect.poll(() => navigations(page)).toEqual([{ path: "", replace: true }]);
  await noErrors(page);
});

test("back and forward close and reopen the game", async ({ page }) => {
  await open(page, { route: "" });
  await tile(page, "Velocity Circuit").click();
  await expect(title(page)).toHaveText("Velocity Circuit");
  await page.evaluate(() => history.back());
  await expect(dialog(page)).toBeHidden();
  expect((await navigations(page)).length).toBe(2); // closing by the back button navigates no further
  await route(page, "/game/xbox/1A2B3C4D"); // forward
  await expect(title(page)).toHaveText("Velocity Circuit");
  await route(page, "/game/xbox/1A2B3C4D"); // the same address again: nothing changes
  await route(page, "/game/steam/900001"); // another game's address replaces the open one
  await expect(title(page)).toHaveText("Starfall Tactics");
  await page.keyboard.press("Escape");
  await expect.poll(async () => (await navigations(page)).at(-1)).toEqual({ path: "", replace: true });
  await noErrors(page);
});

test("addresses that match no game open nothing", async ({ page }) => {
  for (const path of ["/game/steam/nope", "/game/steam/%E0%A4%A", "/achievements", "/game/steam"]) {
    await open(page, { route: path });
    await page.clock.runFor(1000);
    await expect(dialog(page)).toBeHidden();
  }
  await route(page, ""); // a route with no game while nothing is open
  await expect(dialog(page)).toBeHidden();
  await noErrors(page);
});

test("an address that arrives before the first load waits for it", async ({ page }) => {
  await open(page, { route: "", delay: { games: 2000 }, mount: false });
  await page.evaluate(() => window.mount());
  await route(page, "/game/steam/900001");
  await expect(dialog(page)).toBeHidden();
  await page.clock.runFor(2500);
  await expect(title(page)).toHaveText("Starfall Tactics");
  await noErrors(page);
});
