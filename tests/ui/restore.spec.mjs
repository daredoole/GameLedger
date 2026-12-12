// Restore from an export: admins send a GameLedger export back in parts small enough for Home Assistant.
import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const ADMIN = { id: "u-admin", name: "Admin", is_admin: true };
const row = () => ({ platform: "pc", game_id: "1", day: "2026-11-01", minutes: 1 }); // 60 bytes
const EXPORT = {
  format: "gameledger",
  version: 1,
  games: [{ platform: "steam", game_id: "1", name: "One" }],
  daily: Array.from({ length: 20001 }, row),
  sessions: [{ platform: "steam", game_id: "1", start: 1, end: 61, note: "x".repeat(1600000) }],
  achievements: [],
};
const file = (body, name = "gameledger-all.json") => ({
  name,
  mimeType: "application/json",
  buffer: Buffer.from(typeof body === "string" ? body : JSON.stringify(body)),
});
const section = (page) =>
  page.locator("#settings section").filter({ has: page.getByRole("heading", { name: "Restore from an export" }) });
const calls = (page) => page.evaluate(() => window.calls.filter((c) => c.type === "game_ledger/import_history"));
const ADDED = { games: 1, days: 2, sessions: 0, achievements: 0, notes: 1, skipped: 3 };

test("an admin restores an export in parts, then the page reloads", async ({ page }) => {
  await open(page, { user: ADMIN, data: data((d) => (d.import_history = ADDED)) });
  await page.getByRole("button", { name: "Settings" }).click();
  const before = (await page.evaluate(() => window.calls.filter((c) => c.type === "game_ledger/summary"))).length;
  await section(page).getByLabel("GameLedger export").setInputFiles(file(EXPORT));
  await page.click(".confirm-import");
  await expect(section(page).getByRole("status")).toHaveText(
    "Added 4 games, 8 days, 4 notes · skipped 12 already recorded or for games not here.",
  );
  const sent = await calls(page);
  // Games first; 20,001 days in two parts; a session too big to share a part; then finish.
  expect(sent.map((m) => Object.keys(m).filter((k) => k !== "type"))).toEqual(
    [["games"], ["daily"], ["daily"], ["sessions"]].concat([["finish"]]),
  );
  expect(sent[1].daily).toHaveLength(20000);
  expect(sent[2].daily).toHaveLength(1);
  expect(sent.at(-1).finish).toBe(true);
  await expect
    .poll(async () => (await page.evaluate(() => window.calls.filter((c) => c.type === "game_ledger/summary"))).length)
    .toBeGreaterThan(before);
  await noErrors(page);
});

test("one of each, nothing new, files that are not exports, and a failed part", async ({ page }) => {
  const one = { games: 1, days: 1, sessions: 1, achievements: 1, notes: 1, skipped: 0 };
  await open(page, { user: ADMIN, data: data((d) => (d.import_history = one)) });
  await page.getByRole("button", { name: "Settings" }).click();
  const input = section(page).getByLabel("GameLedger export");
  const status = section(page).getByRole("status");
  await input.setInputFiles(file({ format: "gameledger", version: 1, notes: [{ platform: "steam", game_id: "1" }] }));
  await page.click(".confirm-import");
  await expect(status).toHaveText("Added 1 game, 1 day, 1 session, 1 achievement, 1 note.");

  for (const bad of [
    "not json",
    {format:"gameledger",version:1,notes:[null]},
    {format:"gameledger",version:1,notes:[{game_id:"10"}]},
    JSON.stringify({ format: "other", version: 1 }),
    JSON.stringify({ format: "gameledger", version: 2 }),
    "null",
  ]) {
    await input.setInputFiles(file(bad));
    await expect(status).toHaveText("That is not a GameLedger export (JSON).");
  }
  await input.setInputFiles([]);

  await open(page, {
    user: ADMIN,
    data: data((d) => (d.import_history = { ...one, games: 0, days: 0, sessions: 0, achievements: 0, notes: 0 })),
  });
  await page.getByRole("button", { name: "Settings" }).click();
  await section(page)
    .getByLabel("GameLedger export")
    .setInputFiles(file({ format: "gameledger", version: 1 }));
  await expect(section(page).getByRole("status")).toHaveText("Nothing new to add.");

  await open(page, { user: ADMIN, fail: { import_history: { code: "invalid_format", message: "bad row" } } });
  await page.getByRole("button", { name: "Settings" }).click();
  await section(page).getByLabel("GameLedger export").setInputFiles(file(EXPORT));
  await page.click(".confirm-import");
  await expect(section(page).getByRole("status")).toHaveText("Import failed: bad row");
  await noErrors(page);
});

test("only admins see it", async ({ page }) => {
  await open(page, { user: { id: "u-kid", name: "Kid", is_admin: false } });
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(section(page)).toHaveCount(0);
});

test("restore previews duplicates and supports cancellation or an empty result",async({page})=>{
  const d=data(x=>x.import_history={games:0,days:0,sessions:0,notes:0,achievements:0,skipped:0});
  await open(page,{user:ADMIN,data:d});
  const x=file({format:"gameledger",version:1,games:[{platform:d.games[0].platform,game_id:d.games[0].id}]});
  await page.click("#prefs");
  const input=section(page).getByLabel("GameLedger export");
  await input.setInputFiles(x);
  await expect(section(page)).toContainText("1 existing games");
  await section(page).getByText("Cancel").click();
  expect(await calls(page)).toHaveLength(0);
  await input.setInputFiles(x);
  await page.click(".confirm-import");
  await expect(section(page)).toContainText("Nothing new to add.");
});
