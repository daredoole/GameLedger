// Year on year: genre and time-of-day shares, this year so far against last year.
import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const MIX = [
  {
    year: 2026,
    genres: {
      steam: { Action: 300, RPG: 100, Strategy: 50, Indie: 20, Shooter: 10, Sports: 10, Racing: 5 },
      xbox: { Puzzle: 5 },
    },
    unknown: { steam: 500 },
    tod: { steam: { evening: 300, night: 100 }, xbox: { morning: 100 } },
  },
  {
    year: 2025,
    genres: { steam: { RPG: 300, Action: 100, Shooter: 50, Horror: 25 } },
    unknown: {},
    tod: { steam: { afternoon: 200, evening: 200 } },
  },
];
const section = (page) => page.locator('[data-section="mix"]');
const rows = (page, title) => section(page).locator(".mix-block", { hasText: title }).locator(".mix-row");

test("genres and times of day compare this year with last", async ({ page }) => {
  await open(page, { data: data((d) => (d.summary.mix = MIX)) });
  await expect(page.locator("#mix-sub")).toHaveText("2026 so far against 2025");
  await expect(page.locator("#mix-key .k")).toHaveText(["2026", "2025"]);
  const genres = rows(page, "Genres");
  await expect(genres).toHaveCount(7); // six genres and the rest
  await expect(genres.nth(0)).toContainText("Action60%+39 pts");
  await expect(genres.nth(1)).toContainText("RPG20%−43 pts");
  await expect(genres.nth(4)).toContainText("Shooter"); // a tie this year goes to last year's larger share
  await expect(genres.nth(5)).toContainText("Sports");
  await expect(genres.nth(6)).toContainText("Other3 genres"); // Puzzle, Racing and Horror (last year only)
  await expect(section(page).locator(".mix-note").first()).toHaveText(
    "Genres are known for 50% of 2026's play; more fill in as store pages load.",
  );
  const tod = rows(page, "Time of day");
  await expect(tod).toHaveCount(4);
  await expect(tod.nth(0)).toContainText("Morning5–1220%+20 pts");
  await expect(tod.nth(1)).toContainText("Afternoon12–170%−50 pts");
  await expect(tod.nth(2)).toContainText("Evening17–2260%+10 pts");
  await genres.nth(0).focus();
  await expect(page.locator("#tip")).toContainText("Action");
  await expect(page.locator("#tip")).toContainText("2025");
  await genres.nth(0).blur();
  await genres.nth(1).hover();
  await expect(page.locator("#tip")).toContainText("RPG");
  await page.mouse.move(0, 0);

  await page.click('#f-platform button:text-is("Xbox")'); // the mix follows the platform filter
  await expect(page.locator("#mix-sub")).toHaveText("2026 so far");
  await expect(page.locator("#mix-key .k")).toHaveText(["2026"]);
  await expect(rows(page, "Genres")).toHaveText(["Puzzle100%"]);
  await rows(page, "Genres").nth(0).hover();
  await expect(page.locator("#tip")).not.toContainText("2025");
  await expect(rows(page, "Time of day").nth(0)).toContainText("Morning5–12100%");
  await expect(section(page).locator(".mix-note")).toHaveText(["From tracked and imported sessions."]);
  await noErrors(page);
});

test("partial years and nothing to compare", async ({ page }) => {
  const same = [
    { year: 2026, genres: { steam: { RPG: 60 } }, unknown: {}, tod: {} },
    { year: 2025, genres: { steam: { RPG: 30 } } },
  ];
  await open(page, { data: data((d) => (d.summary.mix = same)) });
  await expect(rows(page, "Genres")).toHaveText(["RPG100%same"]);
  await expect(section(page).locator(".mix-block")).toHaveCount(1); // no sessions: no time of day
  const lastOnly = [
    { year: 2026, genres: {}, unknown: {}, tod: {} },
    { year: 2025, genres: { steam: { RPG: 30 } }, unknown: { steam: 10 }, tod: { steam: { night: 30 } } },
  ];
  await open(page, { data: data((d) => (d.summary.mix = lastOnly)) });
  await expect(page.locator("#mix-sub")).toHaveText("2026 so far against 2025");
  await expect(rows(page, "Time of day").nth(3)).toContainText("Night22–50%−100 pts");
  await expect(rows(page, "Genres")).toHaveText(["RPG0%−100 pts"]);
  await expect(section(page).locator(".mix-note")).toHaveCount(1); // nothing unknown this year
  const many = [
    { year: 2026, genres: { steam: { A: 7, B: 6, C: 5, D: 4, E: 3, F: 2, G: 1 } } },
    { year: 2025 }, // nothing last year: no comparison
  ];
  await open(page, { data: data((d) => (d.summary.mix = many)) });
  await expect(page.locator("#mix-sub")).toHaveText("2026 so far");
  await expect(rows(page, "Genres")).toHaveCount(7); // seven genres: no Other of one
  await expect(rows(page, "Genres").nth(6)).toHaveText(/^G\d+%$/);
  const eight = [{ year: 2026, genres: { steam: { A: 8, B: 7, C: 6, D: 5, E: 4, F: 3, G: 2, H: 1 } } }, { year: 2025 }];
  await open(page, { data: data((d) => (d.summary.mix = eight)) });
  await expect(rows(page, "Genres").nth(6)).toHaveText(/^Other2 genres\d+%$/);
  const sessionsOnly = [
    { year: 2026, genres: {}, unknown: {}, tod: {} },
    { year: 2025, genres: {}, unknown: {}, tod: { steam: { morning: 5 } } },
  ];
  await open(page, { data: data((d) => (d.summary.mix = sessionsOnly)) });
  await expect(rows(page, "Time of day").nth(0)).toContainText("Morning5–120%−100 pts");
  const unknownOnly = [{ year: 2026, genres: {}, unknown: { steam: 10 }, tod: {} }];
  await open(page, { data: data((d) => (d.summary.mix = unknownOnly)) });
  await expect(section(page).locator(".empty")).toBeVisible();
  for (const mix of [[], undefined]) {
    await open(page, { data: data((d) => (d.summary.mix = mix)) });
    await expect(section(page).locator(".empty")).toHaveText(
      "Genres and times of day show here once there is play to compare.",
    );
    await expect(page.locator("#mix-sub")).toHaveText("");
  }
  await noErrors(page);
});

test("where you play: hours per device, and the device in a game's sessions", async ({ page }) => {
  await open(page, {
    data: data((d) => {
      d.summary.mix = MIX;
      d.summary.devices = [
        { device: "Steam Deck", sessions: 12, hours: 20 },
        { device: "Moonlight", sessions: 1, hours: 5 },
        { device: "Nothing yet", sessions: 1, hours: 0 },
      ];
      const g = d.game["xbox/1A2B3C4D"];
      g.sessions = [
        {
          start: g.sessions[0]?.start ?? 1796860000,
          end: (g.sessions[0]?.start ?? 1796860000) + 3600,
          source: null,
          device: "Steam Deck",
        },
      ];
    }),
  });
  const devices = rows(page, "Where you play");
  await expect(devices).toHaveCount(2);
  await expect(devices.nth(0)).toContainText("Steam Deck12 sessions20h");
  await expect(devices.nth(1)).toContainText("Moonlight1 session5h");
  await expect(devices.nth(1).locator(".bar i")).toHaveAttribute("style", /width: 25%/);
  await devices.nth(0).focus();
  await expect(page.locator("#tip")).toContainText("last 12 months");
  await devices.nth(0).blur();
  await devices.nth(1).hover();
  await expect(page.locator("#tip")).toContainText("Moonlight");
  await page.mouse.move(0, 0);
  await expect(section(page).locator(".mix-note").last()).toHaveText(
    "Last 12 months, every account, where the device is known.",
  );
  await page.locator("#library .tile", { hasText: "Velocity Circuit" }).click();
  await expect(page.locator("#modal .sessions span").first()).toContainText("1h 0m · Steam Deck");
  await noErrors(page);
});

test("no devices known: no Where you play", async ({ page }) => {
  await open(page, { data: data((d) => ((d.summary.mix = MIX), (d.summary.devices = []))) });
  await expect(section(page).locator(".mix-block", { hasText: "Where you play" })).toHaveCount(0);
  await noErrors(page);
});
