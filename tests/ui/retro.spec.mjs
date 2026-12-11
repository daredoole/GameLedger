// RetroAchievements: its platform filter, colour and the game's RetroAchievements page.
import { data, DEMO, expect, noErrors, open, test } from "./fixtures.mjs";

const game = {
  id: "1446",
  name: "Cold Ridge",
  platform: "retro",
  minutes: 95,
  devices: ["Mega Drive / Genesis"],
  cover: [],
  hero: [],
  last_played: DEMO.generated_at - 3600,
  ach_total: 30,
  ach_unlocked: 12,
  score_total: 150,
  score_unlocked: 60,
};

const withRetro = (edit) =>
  data((d) => {
    d.summary.configured.retro = true;
    d.games.push({ ...game });
    d.game["retro/1446"] = { game: { ...game }, achievements: [], daily: [], sessions: [], friends: [] };
    if (edit) edit(d);
  });

test("the Retro filter, its colour and the game's RetroAchievements page", async ({ page }) => {
  await open(page);
  await expect(page.locator('#f-platform button[data-v="retro"]')).toBeHidden();
  await open(page, { data: withRetro() });
  const button = page.locator('#f-platform button[data-v="retro"]');
  await expect(button).toHaveText("Retro");
  await button.click();
  await expect(page.locator("#library .tile")).toHaveCount(1);
  await expect(page.locator("#kpis .kpi").nth(5).locator(".value")).toHaveText("Cold Ridge");
  const colour = await page.evaluate(() =>
    getComputedStyle(document.documentElement).getPropertyValue("--retro").trim(),
  );
  expect(colour).toBe("#b8860b");

  await page.locator("#library .tile").first().click();
  const link = page.locator("#modal").getByRole("link", { name: "RetroAchievements ↗" });
  await expect(link).toHaveAttribute("href", "https://retroachievements.org/game/1446");
  await expect(page.locator("#modal .badge.retro")).toContainText("Retro");
  await noErrors(page);
});

test("a RetroAchievements game with an odd id has no page link", async ({ page }) => {
  await open(page, {
    data: withRetro((d) => {
      d.games.at(-1).id = "x1";
      d.game["retro/x1"] = { ...d.game["retro/1446"], game: { ...game, id: "x1" } };
    }),
  });
  await page.locator('#f-platform button[data-v="retro"]').click();
  await page.locator("#library .tile").first().click();
  await expect(page.locator("#modal").getByRole("link", { name: /Store|RetroAchievements/ })).toBeHidden();
  await noErrors(page);
});
