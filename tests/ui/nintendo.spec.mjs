// Nintendo Switch: the platform filter, its colour in the charts, and the tile for platforms without a score.
import { data, DEMO, expect, noErrors, open, test } from "./fixtures.mjs";

const kpi = (page) => page.locator("#kpis .kpi").nth(5);
const DAY = (DEMO.generated_at - 86400) * 1000;
const iso = (ms) => new Date(ms).toISOString().slice(0, 10);

const withSwitch = data((d) => {
  d.summary.configured.nintendo = true;
  d.games.push(
    {
      id: "kart-racer",
      name: "Kart Racer",
      platform: "nintendo",
      minutes: 754,
      devices: ["Switch"],
      cover: [],
      hero: [],
      last_played: DEMO.generated_at - 600,
      ach_total: null,
      ach_unlocked: null,
      score_total: null,
      score_unlocked: null,
    },
    {
      id: "puzzle-isle",
      name: null,
      platform: "nintendo",
      minutes: 95,
      devices: ["Switch"],
      cover: [],
      hero: [],
      last_played: DEMO.generated_at - 86400,
      ach_total: null,
      ach_unlocked: null,
      score_total: null,
      score_unlocked: null,
    },
  );
  const row = {
    day: iso(DAY),
    id: "kart-racer",
    name: "Kart Racer",
    platform: "nintendo",
    minutes: 80,
  };
  for (const rows of Object.values(d.daily)) rows.push(row);
  d.game["nintendo/kart-racer"] = {
    ...d.game["epic/Lighthouse"],
    achievements: [],
    daily: [row],
    sessions: [],
  };
});

test("the Switch filter shows its games, colour and most played game", async ({
  page,
}) => {
  await open(page);
  await expect(
    page.locator('#f-platform button[data-v="nintendo"]'),
  ).toBeHidden(); // not set up

  await open(page, { data: withSwitch });
  const button = page.locator('#f-platform button[data-v="nintendo"]');
  await expect(button).toHaveText("Switch");
  await expect(page.locator("#daily-legend")).toContainText("Switch");
  await button.click();
  await expect(page.locator("#library .tile")).toHaveCount(2);
  await expect(kpi(page).locator(".label")).toHaveText("Most played");
  await expect(kpi(page).locator(".value")).toHaveText("Kart Racer");
  await expect(kpi(page).locator(".sub")).toHaveText(/lifetime$/);
  await page.locator("#library .tile", { hasText: "Kart Racer" }).click();
  await expect(page.locator("#modal .hero-meta .badge.nintendo")).toHaveText(
    "Switch",
  );
  await noErrors(page);
});

test("the most played tile names unnamed games (named on load) and says when nothing was played", async ({
  page,
}) => {
  const unnamed = data((d) => {
    d.summary.configured.nintendo = true;
    d.games.push({
      id: "x",
      name: null,
      platform: "nintendo",
      minutes: 30,
      devices: [],
      cover: [],
      hero: [],
      last_played: DEMO.generated_at,
      ach_total: null,
      ach_unlocked: null,
      score_total: null,
      score_unlocked: null,
    });
  });
  await open(page, { data: unnamed });
  await page.locator('#f-platform button[data-v="nintendo"]').click();
  await expect(kpi(page).locator(".value")).toHaveText("Unknown game");

  const idle = data((d) => {
    for (const g of d.games) if (g.platform === "epic") g.minutes = 0;
  });
  await open(page, { data: idle });
  await page.locator('#f-platform button[data-v="epic"]').click();
  await expect(kpi(page).locator(".label")).toHaveText("Most played");
  await expect(kpi(page).locator(".value")).toHaveText("—");
  await expect(kpi(page).locator(".sub")).toHaveText("nothing played yet");
  await noErrors(page);
});
