// Export from Settings: the whole history as JSON, or one table as CSV that spreadsheets read safely.
import { readFile } from "node:fs/promises";
import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const T = 1796000000; // seconds
const EXPORT = {
  format: "gameledger",
  version: 1,
  exported_at: T,
  player: "Player One!",
  games: [
    {
      platform: "steam",
      game_id: "10",
      name: '=HYPERLINK("x"), "quoted"',
      minutes_total: 600,
      last_played: T,
      ach_unlocked: 3,
      ach_total: 10,
      score_unlocked: null,
      score_total: null,
      first_seen: null,
    },
    { platform: "mystery", game_id: "m1", name: "Line\nbreak", minutes_total: 5, last_played: null },
  ],
  daily: [{ platform: "steam", game_id: "10", day: "2026-11-02", minutes: 61.26, source: "live" }],
  estimates: [
    { platform: "steam", game_id: "10", day: "2026-11-01", minutes: 30, kind: "evidence" },
    { platform: "steam", game_id: "10", day: "2026-11-03", minutes: 5, kind: "evidence" },
    { platform: "steam", game_id: "gone", day: "2026-11-02", minutes: 5, kind: "evidence" },
    { platform: "mystery", game_id: "m1", day: "2026-11-04", minutes: 1, kind: "evidence" },
  ],
  sessions: [
    { platform: "steam", game_id: "10", name: "+Plus", start: T, end: T + 3600, source: "live", device: null },
    { platform: "mystery", game_id: "m1", name: "@at", start: T, end: T + 60, source: "steam_log", device: "Deck" },
  ],
  achievements: [
    {
      platform: "steam",
      game_id: "10",
      ach_id: "a",
      name: "-minus",
      description: "\tTabbed",
      unlocked: 1,
      unlocked_at: T,
      rarity: 4.5,
      score: null,
      tier: null,
    },
    { platform: "mystery", game_id: "zz", ach_id: "b", name: "Locked", unlocked: 0, unlocked_at: null },
  ],
  notes: [],
};
// Local time as the page shows it: the browser runs in the configured time zone, not the test's.
const local = (t) =>
  new Date(t * 1000).toLocaleString("sv-SE", { timeZone: "America/New_York", hour12: false }).replace(",", "");
const section = (page) =>
  page.locator("#settings section").filter({ has: page.getByRole("heading", { name: "Export", exact: true }) });

async function grab(page, name) {
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    section(page).getByRole("button", { name, exact: true }).click(),
  ]);
  return { name: file.suggestedFilename(), text: await readFile(await file.path(), "utf8") };
}

test("everything as JSON, and each table as CSV", async ({ page }) => {
  await open(page, { data: data((d) => (d.export = EXPORT)) });
  await page.getByRole("button", { name: "Settings" }).click();
  const status = section(page).getByRole("status");

  const json = await grab(page, "Everything (JSON)");
  expect(json.name).toMatch(/^gameledger-player-one-all-\d{4}-\d\d-\d\d\.json$/);
  expect(JSON.parse(json.text)).toEqual(EXPORT);
  await expect(status).toHaveText("Downloaded JSON.");

  const games = await grab(page, "Games (CSV)");
  expect(games.name).toMatch(/^gameledger-player-one-games-.*\.csv$/);
  expect(games.text).toBe(
    "﻿Platform,Game id,Game,Minutes played,Last played,Achievements,Of,Score,Of score,First seen\r\n" +
      `Steam,10,"'=HYPERLINK(""x""), ""quoted""",600,${local(T)},3,10,,,\r\n` +
      'mystery,m1,"Line\nbreak",5,,,,,,\r\n',
  );

  const days = await grab(page, "Play per day (CSV)");
  expect(days.text).toBe(
    "﻿Day,Platform,Game id,Game,Minutes,Kind\r\n" +
      `2026-11-01,Steam,10,"'=HYPERLINK(""x""), ""quoted""",30,estimated\r\n` +
      `2026-11-02,Steam,10,"'=HYPERLINK(""x""), ""quoted""",61.3,tracked\r\n` +
      "2026-11-02,Steam,gone,,5,estimated\r\n" +
      `2026-11-03,Steam,10,"'=HYPERLINK(""x""), ""quoted""",5,estimated\r\n` +
      '2026-11-04,mystery,m1,"Line\nbreak",1,estimated\r\n',
  );

  const sessions = await grab(page, "Sessions (CSV)");
  expect(sessions.text).toBe(
    "﻿Start,End,Minutes,Platform,Game id,Game,Device,Source\r\n" +
      `${local(T)},${local(T + 3600)},60,Steam,10,'+Plus,,live\r\n` +
      `${local(T)},${local(T + 60)},1,mystery,m1,'@at,Deck,steam_log\r\n`,
  );

  const ach = await grab(page, "Achievements (CSV)");
  expect(ach.text).toBe(
    "﻿Platform,Game id,Game,Achievement,Description,Unlocked,Unlocked at,Rarity %,Score,Tier\r\n" +
      `Steam,10,"'=HYPERLINK(""x""), ""quoted""",'-minus,'\tTabbed,yes,${local(T)},4.5,,\r\n` +
      "mystery,zz,,Locked,,no,,,,\r\n",
  );
  await expect(status).toHaveText("Downloaded Achievements CSV.");
  await page.clock.runFor(1000); // the download links are let go after a second
  await noErrors(page);
});

test("a player with no name, and an export that fails", async ({ page }) => {
  await open(page, { data: data((d) => (d.export = { ...EXPORT, player: "!!!" })) });
  await page.getByRole("button", { name: "Settings" }).click();
  expect((await grab(page, "Everything (JSON)")).name).toMatch(/^gameledger-history-all-/);

  await open(page, { data: data((d) => (d.export = { ...EXPORT, player: null })) });
  await page.getByRole("button", { name: "Settings" }).click();
  expect((await grab(page, "Sessions (CSV)")).name).toMatch(/^gameledger-history-sessions-/);

  await open(page, { fail: { export: { code: "unauthorized", message: "Only this player or an admin" } } });
  await page.getByRole("button", { name: "Settings" }).click();
  await section(page).getByRole("button", { name: "Games (CSV)" }).click();
  await expect(section(page).getByRole("status")).toHaveText("Export failed: Only this player or an admin");
  await noErrors(page);
});
