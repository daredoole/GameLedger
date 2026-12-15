// Your notes on a game: status, rating, price paid (and so cost per hour) and free text, saved as they change.
import { calls, data, expect, noErrors, open, test } from "./fixtures.mjs";

const dialog = (page) => page.locator("#modal");
const openGame = (page, name) => page.locator("#library .tile", { hasText: name }).click();
const section = (page) => dialog(page).locator(".your-notes");
const status = (page) => section(page).getByRole("status");
const lastSave = async (page) => {
  const { type, ...msg } = (await calls(page, "set_notes")).at(-1);
  return msg;
};

test("status, rating, price and notes save as they change and come back when reopened", async ({ page }) => {
  await open(page, { config: { currency: "USD" } });
  await openGame(page, "Starfall Tactics"); // 145 h on Steam
  const notes = section(page);
  await expect(notes.getByLabel("Status")).toHaveValue("");
  await expect(notes.getByRole("button", { name: /of 5/ })).toHaveText(["☆", "☆", "☆", "☆", "☆"]);

  await notes.getByLabel("Status").selectOption("Playing");
  await expect(status(page)).toHaveText("Saved");
  expect(await lastSave(page)).toEqual({ platform: "steam", game_id: "900001", status: "playing", rating: null, notes: "", price: null });

  await notes.getByRole("button", { name: "4 of 5" }).click();
  await expect(notes.getByRole("button", { name: "4 of 5" })).toBeFocused();
  await expect(notes.getByRole("button", { name: /of 5/ })).toHaveText(["★", "★", "★", "★", "☆"]);
  await expect(notes.getByRole("button", { name: "4 of 5" })).toHaveAttribute("aria-pressed", "true");

  await notes.getByLabel("Price paid").fill("29");
  await notes.getByLabel("Price paid").press("Tab");
  await expect(notes).toContainText("$0.20 per hour played");
  await notes.getByLabel("Notes").fill("  Up to chapter 6  ");
  await notes.getByLabel("Notes").press("Tab");
  await expect.poll(() => lastSave(page)).toEqual({
    platform: "steam", game_id: "900001", status: "playing", rating: 4, notes: "Up to chapter 6", price: 29, currency: "USD",
  });

  await page.keyboard.press("Escape");
  const tile = page.locator("#library .tile", { hasText: "Starfall Tactics" });
  await expect(tile.locator(".lp")).toContainText("Playing");
  await expect(tile).toBeFocused();
  await openGame(page, "Starfall Tactics");
  await expect(section(page).getByLabel("Status")).toHaveValue("playing");
  await expect(section(page).getByLabel("Price paid")).toHaveValue("29");
  await expect(section(page).getByLabel("Notes")).toHaveValue("Up to chapter 6");
  await expect(section(page).getByRole("button", { name: "4 of 5" })).toHaveAttribute("aria-pressed", "true");

  // The same star again clears the rating; an empty price and status clear them too.
  await section(page).getByRole("button", { name: "4 of 5" }).click();
  await expect(section(page).getByRole("button", { name: "1 of 5" })).toHaveAttribute("aria-pressed", "false");
  await section(page).getByLabel("Price paid").fill("");
  await section(page).getByLabel("Price paid").press("Tab");
  await expect(section(page)).not.toContainText("per hour played");
  await section(page).getByLabel("Status").selectOption("No status");
  await expect.poll(() => lastSave(page)).toEqual({
    platform: "steam", game_id: "900001", status: null, rating: null, notes: "Up to chapter 6", price: null,
  });
  await noErrors(page);
});

test("saved notes show at once; no currency means a plain amount; short play has no cost per hour", async ({ page }) => {
  const d = data((x) => {
    x.game["steam/900001"].notes = { status: "completed", rating: 5, notes: "Loved it", price: 15, updated: 1 };
    x.game["xbox/1A2B3C4D"].notes = { status: "backlog", rating: null, notes: "", price: 60, updated: 1 };
    x.game["xbox/1A2B3C4D"].game.minutes = 30;
  });
  await open(page, { data: d });
  await openGame(page, "Starfall Tactics");
  await expect(section(page).getByLabel("Status")).toHaveValue("completed");
  await expect(section(page).getByLabel("Status").locator("option:checked")).toHaveText("100%");
  await expect(section(page)).toContainText("0.1 per hour played"); // 15 over 145 h, no currency set
  await page.keyboard.press("Escape");
  await openGame(page, "Velocity Circuit");
  await expect(section(page).getByLabel("Status")).toHaveValue("backlog");
  await expect(section(page).getByLabel("Price paid")).toHaveValue("60");
  await expect(section(page)).not.toContainText("per hour played");
  await noErrors(page);
});

test("a failed save says so, and so does a save this user may not make", async ({ page }) => {
  await open(page, { fail: { set_notes: true } });
  await openGame(page, "Starfall Tactics");
  await section(page).getByLabel("Status").selectOption("Dropped");
  await expect(status(page)).toHaveText("Could not save. Try again.");

  await open(page, { fail: { set_notes: { code: "unauthorized", message: "no" } } });
  await openGame(page, "Starfall Tactics");
  await section(page).getByRole("button", { name: "2 of 5" }).click();
  await expect(status(page)).toHaveText("Only this player or an admin can change these notes.");
  await noErrors(page);
});

test("notes are text, never markup", async ({ page }) => {
  const xss = '<img src=x onerror="window.pwned=1">';
  const d = data((x) => {
    x.game["steam/900001"].notes = { status: "beaten", rating: null, notes: xss, price: null, updated: 1 };
  });
  await open(page, { data: d });
  await openGame(page, "Starfall Tactics");
  await expect(section(page).getByLabel("Notes")).toHaveValue(xss);
  expect(await page.evaluate(() => window.pwned)).toBeUndefined();
  await expect(section(page).locator("img")).toHaveCount(0);
  await noErrors(page);
});

test("a status edit updates the filtered list on return and keeps focus when the game drops out", async ({ page }) => {
  await open(page);
  await page.fill("#q", "Starfall Tactics");
  await page.selectOption("#status", "none");
  await openGame(page, "Starfall Tactics");
  await section(page).getByLabel("Status").selectOption("Playing");
  await expect(status(page)).toHaveText("Saved");
  await page.keyboard.press("Escape");
  await expect(page.locator(".lib-empty button")).toBeFocused();
  await page.selectOption("#status", "playing");
  await expect(page.locator("#library .lp")).toContainText("Playing");
  await noErrors(page);
});

test("a slow status save updates the library even after leaving the page", async ({ page }) => {
  await open(page, { delay: { set_notes: 1500 } });
  await openGame(page, "Starfall Tactics");
  await section(page).getByLabel("Status").selectOption("Playing");
  await page.keyboard.press("Escape");
  await page.locator("#q").focus();
  await page.clock.fastForward(1600);
  await expect(page.locator("#library .tile", { hasText: "Starfall Tactics" }).locator(".lp")).toContainText("Playing");
  await expect(page.locator("#q")).toBeFocused();
  await noErrors(page);
});
