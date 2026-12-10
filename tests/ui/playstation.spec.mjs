// PlayStation: the platform filter, trophy level, trophy tiers and comparing with a PlayStation friend.
import { calls, data, expect, noErrors, open, test } from "./fixtures.mjs";

const dialog = (page) => page.locator("#modal");
const tile = (page, name) => page.locator("#library .tile", { hasText: name });
const card = (page, name) => page.locator("#friends .friend", { hasText: name });
const kpi = (page) => page.locator("#kpis .kpi").nth(5);
const COMET = "7700000000000000001";

test("the PlayStation filter shows its games, trophy level and tiered trophies", async ({ page }) => {
  await open(page);
  await expect(page.locator(".prof", { hasText: "Level 214" })).toBeVisible();
  const button = page.locator('#f-platform button[data-v="psn"]');
  await expect(button).toHaveText("PlayStation");
  await button.click();
  await expect(page.locator("#library .tile")).toHaveCount(3);
  await expect(kpi(page).locator(".label")).toHaveText("Trophy level");
  await expect(kpi(page).locator(".value")).toHaveText("214");
  await expect(kpi(page).locator(".sub")).toHaveText("PlayerOne");
  const pills = page.locator("#recent .pill.tier");
  await expect(pills.first()).toBeVisible();
  for (const text of await pills.allTextContents()) expect(["Bronze", "Silver", "Gold"]).toContain(text);
  await expect(page.locator("#recent")).not.toContainText(" G");
  await expect(page.locator("#daily-legend")).toContainText("PlayStation");
  expect(await page.evaluate(() => localStorage.gsPlatform)).toBe("psn");
  await noErrors(page);
});

test("a PlayStation game counts trophies and trophy points, and compares with a friend", async ({ page }) => {
  await open(page);
  await tile(page, "Tidebreaker").click();
  const dlg = dialog(page);
  await expect(dlg.locator(".hero-meta .badge.psn")).toHaveText("PlayStation");
  await expect(dlg.locator(".m-stats")).toContainText("lifetime on PlayStation");
  await expect(dlg.locator(".m-stats")).toContainText("trophy points");
  await expect(dlg.locator(".m-stats")).not.toContainText("gamerscore");
  await expect(dlg.locator("h4", { hasText: "Trophies (" })).toHaveText(/^Trophies \(\d+\/45\)$/);
  await expect(dlg.locator(".ach-list .ach .pill.tier.platinum")).toHaveText("Platinum");
  await expect(dlg.locator(".ach-list .ach.locked .pill.tier.platinum")).toHaveCount(1);
  await dlg.getByRole("button", { name: "Compare trophies with Comet" }).click();
  await expect(dlg.locator("h4", { hasText: "Trophies:" })).toHaveText("Trophies: you and Comet");
  await expect(dlg.locator(".ach.them").first()).toContainText("✓ Comet ·");
  expect((await calls(page, "unlocks")).at(-1)).toEqual({
    type: "game_ledger/unlocks", platform: "psn", game_id: "PPSA10001", friend_id: COMET,
  });
  await noErrors(page);
});

test("PlayStation trophy comparisons say trophies when private or failing", async ({ page }) => {
  const hidden = data((d) => {
    d.unlocks[`psn/PPSA10001/${COMET}`] = { unlocks: null };
  });
  await open(page, { data: hidden });
  await tile(page, "Tidebreaker").click();
  const dlg = dialog(page);
  await dlg.getByRole("button", { name: "Compare trophies with Comet" }).click();
  await expect(dlg).toContainText("Comet keeps their trophies for this game private.");
  await page.keyboard.press("Escape");

  await open(page, { fail: { unlocks: true } });
  await tile(page, "Tidebreaker").click();
  await dlg.getByRole("button", { name: "Compare trophies with Comet" }).click();
  await expect(dlg).toContainText("Could not load Comet's trophies. Try again later.");
});

test("a PlayStation friend compares play time; their other games have no store link", async ({ page }) => {
  await open(page);
  await expect(card(page, "Comet")).toContainText("Playing Tidebreaker");
  await card(page, "Comet").click();
  const dlg = dialog(page);
  await expect(dlg.locator("h2")).toHaveText("Comet");
  await expect(dlg.locator(".m-stats")).toContainText("2games in common");
  await expect(dlg.locator(".m-stats")).toContainText("their play time");
  await expect(dlg.locator(".cmp .legend")).toContainText("YouCometplay time");
  await expect(dlg.locator(".cmp-row")).toHaveCount(2);
  await expect(dlg.locator(".theirs > div", { hasText: "Harbor Lights" })).toBeVisible();
  await expect(dlg.locator(".theirs a")).toHaveCount(0);
  expect(await calls(page, "friend")).toEqual([{ type: "game_ledger/friend", platform: "psn", friend_id: COMET }]);
  await noErrors(page);
});

test("trophy level falls back when PlayStation is missing, unnamed or unscored", async ({ page }) => {
  const noXbox = data((d) => {
    delete d.summary.profiles.xbox;
    d.summary.profiles.psn.name = null;
    d.summary.profiles.psn.score = null;
    d.recent[0] = { ...d.recent[0], tier: "mystery" };
  });
  await open(page, { data: noXbox });
  await expect(kpi(page).locator(".label")).toHaveText("Trophy level");
  await expect(kpi(page).locator(".value")).toHaveText("—");
  await expect(kpi(page).locator(".sub")).toHaveText("PlayStation");
  await expect(page.locator(".prof", { hasText: "PlayStation" })).toBeVisible();
  await expect(page.locator("#recent .pill.tier.mystery")).toHaveText("mystery");

  const noPsn = data((d) => {
    delete d.summary.profiles.psn;
    d.summary.configured.psn = false;
    d.games = d.games.filter((g) => g.platform !== "psn");
  });
  await open(page, { data: noPsn });
  await expect(page.locator('#f-platform button[data-v="psn"]')).toBeHidden();
  await expect(kpi(page).locator(".label")).toHaveText("Gamerscore");

  await noErrors(page);
});

test("the PlayStation filter without a PlayStation profile says so", async ({ page }) => {
  const gone = data((d) => {
    delete d.summary.profiles.psn;
  });
  await open(page, { data: gone, storage: { gsPlatform: "psn" } });
  await expect(kpi(page).locator(".label")).toHaveText("Trophy level");
  await expect(kpi(page).locator(".sub")).toHaveText("PlayStation not connected");
  await noErrors(page);
});
