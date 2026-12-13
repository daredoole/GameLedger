import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const user = { id: "reader" }, key = "game_ledger_library_default";
const path = "/game/steam/900001";
const recent = '#continue .home-game:has-text("Starfall Tactics")';
const remote = page => page.evaluate(([k, p]) => window.userData[k]?.records?.[p]?.objective, [key, path]);

test("a reminder follows the exact copy from Recently played to Library and back", async ({ page }) => {
  const fixture = data(d => {
    const game = { ...d.games.find(g => g.id === "900001"), platform: "xbox", id: "SECOND", minutes: 10, last_played: 0 };
    d.games.push(game);
    d.game["xbox/SECOND"] = { game, achievements: [], daily: [], sessions: [], friends: [] };
  });
  await open(page, { views: true, user, data: fixture });
  await page.click(recent);
  const field = page.locator("#objective");
  await expect(page.locator(".next-time .context")).toContainText("Last session");
  await expect(page.locator(".next-time button")).toBeDisabled();
  const goal = "Open <b>five</b> red doors";
  await field.fill(" " + goal + " ");
  await field.press("Enter");
  await expect.poll(() => remote(page)).toBe(goal);
  await expect(page.locator(".next-time output")).toHaveText("Saved");
  await page.keyboard.press("Escape");
  await expect(page.locator(recent + " .next-note")).toContainText(goal);
  await expect(page.locator(".next-note b")).toHaveCount(0);
  await page.click("[aria-controls=collection]");
  await page.locator("#library .tile", { hasText: "Starfall Tactics" }).click();
  await expect(field).toHaveValue(goal);
  await page.click(".m-head .badge.xbox");
  await expect(field).toHaveValue("");
  await page.click(".m-head .badge.steam");
  await expect(field).toHaveValue(goal);
  await field.fill("");
  await page.click(".next-time button");
  await expect.poll(() => remote(page)).toBe("");
  await page.keyboard.press("Escape");
  await page.click("[aria-controls=hero]");
  await expect(page.locator(recent + " .next-note")).toBeEmpty();
  await noErrors(page);
});

test("only an explicit objective appears on Home, with latest journal text inside details", async ({ page }) => {
  const record = { objective: "Take the south path", entries: [
    { day: "2026-12-06", text: "First note" }, { day: "2026-12-08", text: "Private journal" },
  ] };
  await page.setViewportSize({ width: 320, height: 820 });
  await open(page, { views: true, user, userData: { [key]: { version: 4, records: { [path]: record } } } });
  await expect(page.locator(recent)).toContainText(record.objective);
  await expect(page.locator("#home")).not.toContainText("Private journal");
  await page.click(recent);
  await expect(page.locator(".next-time .excerpt")).toContainText("Private journal");
  await page.click(".journal summary");
  await page.locator(".entries button").first().click();
  await expect(page.locator(".next-time .excerpt")).toContainText("First note");
  await page.locator(".entries button").first().click();
  await expect(page.locator(".next-time .excerpt")).toBeHidden();
  await page.fill("#objective", "x".repeat(220));
  await page.click(".next-time button");
  await expect.poll(() => remote(page)).toBe("x".repeat(180));
  expect(await page.locator(".next-time").evaluate(n => n.scrollWidth - n.clientWidth)).toBe(0);
  await noErrors(page);
});

test("anniversaries respect the platform and require a real day and a library copy", async ({ page }) => {
  const fixture = data(d => {
    const base = { platform: "steam", id: "900001", day: "2025-12-09", minutes: 42 };
    d.daily[371].push(base, { ...base, id: "missing", minutes: 200 },
      { ...base, id: "900002", est: true, minutes: 400 });
  });
  await open(page, { views: true, data: fixture });
  const card = page.locator(".home-anniversary");
  await expect(card).toContainText("Starfall Tactics · 42m");
  await card.click();
  await expect(page.locator(".m-head h2")).toHaveText("Starfall Tactics");
  await page.keyboard.press("Escape");
  await page.selectOption("#platform-choice", "xbox");
  await expect(card).toHaveCount(0);
  await noErrors(page);
});
