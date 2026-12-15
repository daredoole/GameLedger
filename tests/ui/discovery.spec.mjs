import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const user = { id: "reader" }, key = "game_ledger_library_default";
const picks = page => page.locator("#pick-results");
const remote = page => page.evaluate(k => window.userData[k]?.dismissed, key);
const choose = page => page.selectOption("#pick-mood", "unfinished");
const session = (game, minutes, date = "2026-12-04") => {
  const start = Date.parse(date + "T18:00:00-05:00") / 1000;
  return { platform: game.platform, game_id: game.id, start, end: start + minutes * 60 };
};
const library = () => data(d => {
  const [race, star, bay, keep, tide, neon, lantern] = d.games;
  const second = { ...star, platform: "xbox", id: "SECOND", minutes: 90000 };
  race.genres = ["Strategy"];
  race.status = "completed";
  bay.status = "playing";
  keep.status = "beaten";
  tide.excluded = true;
  neon.status = "dropped";
  Object.assign(lantern, { minutes: 0, ach_unlocked: 0, last_played: 0, status: "backlog" });
  d.games = [race, star, second, bay, keep, tide, neon, lantern];
  d.sessions[371] = [
    session(race, 20), session(star, 10, "2026-12-05"), session(star, 40, "2026-12-06"),
    session(star, 120, "2026-08-01"), session(bay, 80, "2026-07-05"),
    { ...session(bay, 120), excluded: true },
  ];
});

test("unfinished games fit measured sessions while other editions, excluded games and completed titles stay out", async ({ page }) => {
  await open(page, { data: library(), views: true, user });
  await choose(page);
  const list = picks(page);
  await expect(list.locator("b")).toHaveText(["Starfall Tactics", "Signal Bay"]);
  await expect(list).toContainText("Steam · 2 sessions · last 90 days");
  await expect(list).toContainText("Also played recently · Strategy");
  await expect(list).toContainText("Typical session · 25m");
  await expect(list).toContainText("No sessions in the last 90 days");
  await list.locator(".pick-game").first().click();
  await expect(page.locator(".m-head .steam")).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.press("Escape");
  await page.selectOption("#pick-time", "15");
  await expect(list.locator(".pick-game")).toHaveCount(0);
  await list.getByRole("button", { name: "Try 30 min" }).click();
  await expect(list.locator(".pick-game")).toHaveCount(1);
  await page.check("#unknown");
  await expect(list.locator(".pick-game")).toHaveCount(2);
  await page.selectOption("#pick-genre", "Strategy");
  await expect(list.locator("b")).toHaveText(["Starfall Tactics"]);
  await page.locator("#habits").getByRole("button", { name: /Evening/ }).click();
  await expect(list).toContainText("Steam · Evening · 2 sessions");
  await noErrors(page);
});

test("dismissal covers store copies, syncs per player and can be reversed without changing the library", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 });
  await open(page, { data: library(), views: true, user });
  await choose(page);
  const dismiss = game => page.getByRole("button", { name: "Dismiss " + game + " from suggestions" });
  await dismiss("Starfall Tactics").press("Enter");
  await expect(page.getByRole("button", { name: "Bring back Starfall Tactics" })).toBeFocused();
  await expect(picks(page)).not.toContainText("Starfall Tactics");
  await expect(page.locator("#continue")).toContainText("Starfall Tactics");
  await expect.poll(() => remote(page)).toEqual(["starfall tactics"]);
  await dismiss("Signal Bay").click();
  await expect(picks(page)).toContainText("No matches");
  await page.getByRole("button", { name: "Bring back Signal Bay" }).click();
  await expect(picks(page)).toContainText("Signal Bay");
  await expect.poll(() => remote(page)).toEqual(["starfall tactics"]);
  const saved = await page.evaluate(() => window.userData);
  await open(page, { data: library(), views: true, user, userData: saved });
  await choose(page);
  await expect(picks(page).locator("b")).toHaveText(["Signal Bay"]);
  await page.selectOption("#platform-choice", "xbox");
  await expect(picks(page)).not.toContainText("Starfall Tactics");
  await page.getByRole("button", { name: "Bring back Starfall Tactics" }).click();
  await expect(picks(page).locator(".pick-game").first()).toBeFocused();
  await expect.poll(() => remote(page)).toEqual([]);
  await expect(picks(page)).toContainText("Starfall Tactics");
  expect(await page.locator("#picks").evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0);
  await noErrors(page);
});

test("a sparse library restores unavailable and malformed picks without inventing a duration", async ({ page }) => {
  const fixture = data(d => {
    d.games = [d.games[0]];
    Object.assign(d.games[0], { status: "playing", minutes: 0, ach_unlocked: 0, genres: [] });
    d.sessions[371] = [];
  });
  await open(page, { data: fixture, user, userData: { [key]: { version: 11, lists: [], dismissed: [null, "gone", "gone", "x".repeat(513)] } } });
  await choose(page);
  await expect(picks(page)).toContainText("No sessions in the last 90 days");
  await page.selectOption("#pick-time", "30");
  await page.getByRole("button", { name: "Restore all picks (1)" }).click();
  await expect(page.locator("#pick-mood")).toBeFocused();
  await expect(picks(page)).toContainText("No matches");
  await page.check("#unknown");
  await expect(picks(page)).toContainText("Velocity Circuit");
  await noErrors(page);
});

test("dismissed games stay with the selected player and never change the other profile", async ({ page }) => {
  const players = [{ entry_id: "one", name: "Player One" }, { entry_id: "two", name: "Player Two" }];
  const one = library(), two = library();
  Object.assign(one.summary, { players, player: "one" });
  Object.assign(two.summary, { players, player: "two" });
  await open(page, { data: one, players: { one, two }, user });
  await choose(page);
  await page.getByRole("button", { name: "Dismiss Signal Bay from suggestions" }).click();
  await expect(picks(page)).not.toContainText("Signal Bay");
  await page.locator("#players").getByRole("button", { name: "Player Two" }).click();
  await expect(picks(page)).toContainText("Signal Bay");
  await expect(page.locator("#pick-undo")).toBeEmpty();
  await page.locator("#players").getByRole("button", { name: "Player One" }).click();
  await expect(page.locator("#pick-undo")).toContainText("Bring back Signal Bay");
  await expect(picks(page)).not.toContainText("Signal Bay");
  await noErrors(page);
});

test("a completion on another store keeps a merged title out of Unfinished", async ({ page }) => {
  const fixture = library();
  fixture.games.find(g => g.id === "SECOND").status = "completed";
  await open(page, { views: true, data: fixture });
  await choose(page);
  await expect(picks(page).locator("b")).toHaveText(["Signal Bay"]);
  await page.selectOption("#platform-choice", "steam");
  await expect(picks(page)).not.toContainText("Starfall Tactics");
  await noErrors(page);
});
