// Search everywhere: Ctrl+K (or Cmd+K, or "/") finds games, friends and achievements, all by keyboard.
import { calls, data, expect, noErrors, open, test } from "./fixtures.mjs";

const palette = (page) => page.locator("#find-dlg");
const input = (page) => palette(page).getByRole("combobox");
const options = (page) => palette(page).getByRole("option");
const heads = (page) => palette(page).locator(".find-h");
const type = async (page, text) => {
  await input(page).fill(text);
  await page.clock.runFor(300); // past the pause before the ledger is asked
};
const withAchievements = data((d) => {
  const det = d.game["steam/900001"];
  det.achievements[0] = { ...det.achievements[0], name: "Zephyr Crown", description: "Win a storm", unlocked: 0, rarity: 4.25, icon_url: null };
  det.achievements[1] = { ...det.achievements[1], name: null, description: "Ride the zephyr", unlocked: 1, rarity: null };
  // A game the library no longer lists still opens from its achievement.
  const ghost = { platform: "steam", id: "770000", name: "Ghost Game", minutes: 5, cover: [], hero: [], devices: [] };
  d.game["steam/770000"] = { game: ghost, achievements: [{ ach_id: "g", name: "Zephyr Ghost", unlocked: 1, rarity: 30, icon_url: "http://img.test/a.png" }], daily: [], sessions: [], friends: [] };
});

test("Ctrl+K opens search: recent games first, then games, friends and achievements as you type", async ({ page }) => {
  await open(page, { data: withAchievements });
  await page.keyboard.press("Control+k");
  await expect(palette(page)).toBeVisible();
  await expect(input(page)).toBeFocused();
  await expect(heads(page)).toHaveText(["Recently played"]);
  await expect(options(page)).toHaveCount(6);
  await expect(options(page).first()).toHaveAttribute("aria-selected", "true");

  await type(page, "lantern");
  await expect(heads(page)).toHaveText(["Games", "Achievements"]);
  await expect(options(page).locator("b").first()).toHaveText("Lantern Drift"); // starts with the words typed
  await expect(options(page).nth(1).locator("b")).toHaveText("Hollow Lantern");
  await expect(options(page).first()).toContainText("PlayStation · ");

  await type(page, "zephyr");
  await expect(heads(page)).toHaveText(["Achievements"]);
  await expect(options(page).locator("b")).toHaveText(["Zephyr Crown", "Hidden achievement", "Zephyr Ghost"]);
  await expect(options(page).first()).toContainText("Starfall Tactics · Steam · locked · 4.3% of players");
  await expect(options(page).nth(1)).toContainText("Starfall Tactics · Steam · unlocked");
  await expect(options(page).nth(2)).toContainText("30% of players");
  await expect(options(page).nth(2).locator("img")).toHaveAttribute("src", "http://img.test/a.png");

  // Arrows move through the results (and wrap); Enter opens the one chosen.
  await page.keyboard.press("ArrowUp");
  await expect(options(page).nth(2)).toHaveAttribute("aria-selected", "true");
  await expect(input(page)).toHaveAttribute("aria-activedescendant", "find-2");
  await page.keyboard.press("ArrowDown");
  await expect(options(page).first()).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(palette(page)).toBeHidden();
  await expect(page.locator("#modal h2")).toHaveText("Starfall Tactics");
  await page.keyboard.press("Escape");

  await page.keyboard.press("Control+k");
  await type(page, "zephyr ghost");
  await options(page).first().click();
  await expect(page.locator("#modal h2")).toHaveText("Ghost Game");
  await noErrors(page);
});

test("friends and games are found and opened; the pointer chooses too", async ({ page }) => {
  await open(page, { data: data((d) => { d.games.push({ platform: "steam", id: "880000", name: "Drift Unplayed", minutes: 0, cover: [], hero: [], devices: [] }); }) });
  await page.click("#find");
  await type(page, "o"); // one letter: games and friends only, the ledger is not asked
  expect(await calls(page, "search")).toHaveLength(0);
  await expect(heads(page)).toContainText(["Friends"]);
  await type(page, "nova");
  await expect(heads(page)).toHaveText(["Friends"]);
  await expect(options(page)).toHaveCount(1);
  await expect(options(page).first()).toContainText("Nova");
  await page.keyboard.press("Enter");
  await expect(page.locator("#modal h2")).toHaveText("Nova");
  await page.keyboard.press("Escape");

  // A game: opened from its row; one never played says so.
  await page.keyboard.press("Control+k");
  await type(page, "neon");
  await page.keyboard.press("Enter");
  await expect(page.locator("#modal h2")).toHaveText("Neon Drift");
  await page.keyboard.press("Escape");

  await page.keyboard.press("Meta+k");
  await type(page, "drift");
  await options(page).nth(1).hover();
  await expect(options(page).nth(1)).toHaveAttribute("aria-selected", "true");
  await options(page).nth(1).hover(); // already chosen: nothing changes
  await expect(options(page).filter({ hasText: "Drift Unplayed" })).toContainText("Steam · not played");
  await expect(options(page).first()).toHaveAttribute("aria-selected", "false");
  await noErrors(page);
});

test('"/" opens search unless you are typing; nothing found says so; Escape closes', async ({ page }) => {
  await open(page);
  await page.locator("#q").focus();
  await page.keyboard.press("/");
  await expect(page.locator("#q")).toHaveValue("/");
  await expect(palette(page)).toBeHidden();
  await page.locator("#q").fill("");
  await page.locator("body").click({ position: { x: 5, y: 5 } });
  await page.keyboard.press("/");
  await expect(palette(page)).toBeVisible();
  await page.keyboard.press("Control+k"); // already open: stays as it is
  await expect(palette(page)).toHaveCount(1);
  await type(page, "zzqq");
  await expect(palette(page).locator(".find-none")).toHaveText("Nothing found.");
  await page.keyboard.press("ArrowDown"); // nothing to move to
  await page.keyboard.press("Enter"); // nothing to open
  await expect(palette(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(palette(page)).toBeHidden();
  await page.locator("#find").focus();
  await page.keyboard.press("?"); // only "/" opens it
  await expect(palette(page)).toBeHidden();
  await noErrors(page);
});

test("a failed, late or abandoned achievement search never lands", async ({ page }) => {
  await open(page, { data: withAchievements, fail: { search: true } });
  await page.keyboard.press("Control+k");
  await type(page, "zephyr");
  await expect(palette(page).locator(".find-none")).toBeVisible(); // games and friends only

  await open(page, { data: withAchievements });
  await page.evaluate(() => { window.__GL__.delay.search = 5000; });
  await page.keyboard.press("Control+k");
  await type(page, "zephyr");
  await input(page).fill("starfall"); // a newer search replaces the slower one
  await page.clock.runFor(6000);
  await expect(options(page).locator("b")).not.toContainText(["Zephyr Crown"]);
  await expect(options(page).first()).toContainText("Starfall Tactics");

  await input(page).fill("zephyr");
  await page.clock.runFor(300);
  await page.keyboard.press("Escape"); // closed before the answer came
  await page.clock.runFor(6000);
  await expect(palette(page)).toBeHidden();
  await noErrors(page);
});

test("search results are text, never markup", async ({ page }) => {
  const xss = '<img src=x onerror="window.pwned=1">zephyr';
  const hostile = data((d) => {
    const det = d.game["steam/900001"];
    det.achievements[0] = { ...det.achievements[0], name: xss, description: xss };
    det.game.name = xss;
  });
  await open(page, { data: hostile });
  await page.keyboard.press("Control+k");
  await type(page, "zephyr");
  await expect(options(page).first().locator("b")).toHaveText(xss);
  await expect(palette(page).locator("img[src='x']")).toHaveCount(0);
  expect(await page.evaluate(() => window.pwned)).toBeUndefined();
  await noErrors(page);
});
