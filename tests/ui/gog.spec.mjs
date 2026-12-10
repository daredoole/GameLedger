// GOG: the platform filter and its most played tile.
import { data, DEMO, expect, noErrors, open, test } from "./fixtures.mjs";

const kpi = (page) => page.locator("#kpis .kpi").nth(5);

test("the GOG filter appears once GOG is set up and shows its most played game", async ({ page }) => {
  await open(page);
  await expect(page.locator('#f-platform button[data-v="gog"]')).toBeHidden();

  const withGog = data((d) => {
    d.summary.configured.gog = true;
    d.games.push({
      id: "1207658924",
      name: "Old Kingdoms",
      platform: "gog",
      minutes: 600,
      devices: ["PC"],
      cover: [],
      hero: [],
      last_played: DEMO.generated_at - 3600,
      ach_total: null,
      ach_unlocked: 12,
      score_total: null,
      score_unlocked: null,
    });
  });
  await open(page, { data: withGog });
  const button = page.locator('#f-platform button[data-v="gog"]');
  await expect(button).toHaveText("GOG");
  await button.click();
  await expect(page.locator("#library .tile")).toHaveCount(1);
  await expect(kpi(page).locator(".label")).toHaveText("Most played");
  await expect(kpi(page).locator(".value")).toHaveText("Old Kingdoms");
  await noErrors(page);
});
