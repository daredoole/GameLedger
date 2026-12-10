// Play history: admins add real Steam sessions from the Steam client's process log.
import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const ADMIN = { id: "u-admin", name: "Admin", is_admin: true };
const FILE = {
  name: "gameprocess_log.txt",
  mimeType: "text/plain",
  buffer: Buffer.from("[2026-10-01 20:00:00] log\n"),
};

const openLook = async (page) => {
  await page.getByRole("button", { name: "Look and feel" }).click();
  await expect(page.locator("#settings")).toBeVisible();
};
const section = (page) =>
  page.locator("#settings section").filter({ has: page.getByRole("heading", { name: "Play history" }) });
const status = (page) => section(page).getByRole("status");
const answer = (result) => data((d) => (d.import_steam_log = result));
const calls = (page, kind) => page.evaluate((k) => window.calls.filter((c) => c.type === `game_ledger/${k}`), kind);

test("an admin imports a Steam log and the page reloads", async ({ page }) => {
  await open(page, {
    user: ADMIN,
    data: answer({ added: 12, overlapping: 2, not_in_library: 1, found: 15, first: 1790000000 }),
  });
  await openLook(page);
  await expect(section(page)).toContainText("gameprocess_log.txt");
  await expect(section(page)).toContainText("C:\\Program Files (x86)\\Steam");
  const before = (await calls(page, "summary")).length;
  await section(page).getByLabel("Steam process log").setInputFiles(FILE);
  await expect(status(page)).toHaveText(
    /^Added 12 sessions from .+ · skipped 2 sessions already tracked, 1 session of tools or games not in your library\.$/,
  );
  const [sent] = await calls(page, "import_steam_log");
  expect(sent.text).toBe("[2026-10-01 20:00:00] log\n");
  expect(sent.time_zone).toBeTruthy();
  await expect.poll(async () => (await calls(page, "summary")).length).toBeGreaterThan(before);
  await noErrors(page);
});

test("nothing new, nothing found, one session", async ({ page }) => {
  await open(page, { user: ADMIN, data: answer({ added: 0, overlapping: 3, not_in_library: 0, found: 3, first: 0 }) });
  await openLook(page);
  const input = section(page).getByLabel("Steam process log");
  const before = (await calls(page, "summary")).length;
  await input.setInputFiles(FILE);
  await expect(status(page)).toHaveText("Nothing new to add · skipped 3 sessions already tracked.");
  expect((await calls(page, "summary")).length).toBe(before); // nothing added: no reload
  await page.evaluate(
    () => (window.__GL__.data.import_steam_log = { added: 0, overlapping: 0, not_in_library: 0, found: 0, first: 0 }),
  );
  await input.setInputFiles({ ...FILE, name: "other.txt" });
  await expect(status(page)).toHaveText("No finished game sessions in that file.");
  await page.evaluate(
    () => (window.__GL__.data.import_steam_log = { added: 1, overlapping: 0, not_in_library: 0, found: 1, first: 0 }),
  );
  await input.setInputFiles({ ...FILE, name: "third.txt" });
  await expect(status(page)).toHaveText("Added 1 session.");
  await input.setInputFiles([]); // choosing nothing does nothing
  await expect(status(page)).toHaveText("Added 1 session.");
});

test("too large files and failures are explained", async ({ page }) => {
  await open(page, {
    user: ADMIN,
    fail: { import_steam_log: { code: "not_configured", message: "Steam is not set up for this player" } },
  });
  await openLook(page);
  const input = section(page).getByLabel("Steam process log");
  await input.setInputFiles({ ...FILE, buffer: Buffer.alloc(3_000_001, 0x41) });
  await expect(status(page)).toHaveText("That file is too large: 3 MB at most.");
  expect(await calls(page, "import_steam_log")).toEqual([]);
  await input.setInputFiles(FILE);
  await expect(status(page)).toHaveText("Import failed: Steam is not set up for this player");
  await page.evaluate(() => (window.__GL__.fail.import_steam_log = "plain"));
  await input.setInputFiles({ ...FILE, name: "again.txt" });
  await expect(status(page)).toHaveText("Import failed: plain");
});

test("only admins with Steam see it", async ({ page }) => {
  await open(page, { user: { id: "u-1", name: "Member", is_admin: false } });
  await openLook(page);
  await expect(section(page)).toHaveCount(0);
  await page.keyboard.press("Escape");
  await open(page, { user: ADMIN, data: data((d) => (d.summary.configured.steam = false)) });
  await openLook(page);
  await expect(section(page)).toHaveCount(0);
  await page.keyboard.press("Escape");
  await open(page);
  await openLook(page);
  await expect(section(page)).toHaveCount(0);
});

test("imported play is labelled in the chart tooltip and the game's sessions", async ({ page }) => {
  const imported = data((d) => {
    const sample = d.daily["371"].filter((r) => !r.est && r.platform === "steam").at(-1);
    for (const rows of [d.daily["371"], d.daily["9200"]])
      rows.push({ ...sample, minutes: 90, src: "imported", day: sample.day });
    const sessions = d.game["steam/900001"].sessions;
    sessions[0].source = "steam_log";
    sessions[1].source = "unknown_source";
  });
  await open(page, { data: imported });
  const texts = await page.evaluate(() =>
    [...document.querySelectorAll("#daily .bar-hit[tabindex='0']")].map((el) => {
      const r = el.getBoundingClientRect();
      el.dispatchEvent(new PointerEvent("pointermove", { clientX: r.left + 1, clientY: r.top + 1, bubbles: true }));
      return document.querySelector("#tip").textContent;
    }),
  );
  expect(texts.filter((t) => t.includes("imported history"))).toHaveLength(1);
  await page.locator("#hero .hero-main").click();
  const pills = page.locator("#modal .sessions span");
  await expect(pills.first()).toContainText("· Steam's log");
  await expect(pills.first()).toHaveAttribute("title", "Imported from Steam's log");
  await expect(pills.nth(1)).toHaveText(/^[A-Z][a-z]{2} \d+ · [^·]+$/); // a source the panel does not know: no label
  await expect(pills.nth(1)).not.toHaveAttribute("title", /.+/);
  await noErrors(page);
});

const RECORDS = {
  records: {
    longest_session: {
      value: 245,
      unit: "min",
      platform: "steam",
      game_id: "900001",
      game: "Starfall Tactics",
      day: "2026-11-02",
    },
    best_day: { value: 410, unit: "min", day: "2026-11-02" },
    longest_streak: { value: 1, unit: "days", day: "2026-11-20" },
    best_unlock_day: { value: 1200, unit: "achievements", day: "2026-10-12" },
  },
  milestones: { total_hours: 1000, achievements: 500, completed_games: 1 },
  top_game: { level: 100, platform: "steam", game_id: "900001", game: "Starfall Tactics" },
};
const card = (page) => page.getByRole("region", { name: "Records and milestones" });

test("records and milestones show with every platform", async ({ page }) => {
  await open(page, { data: data((d) => (d.summary.records = RECORDS)) });
  const recs = card(page).locator(".rec");
  await expect(recs).toHaveCount(4);
  await expect(recs.nth(0)).toContainText("Longest session4h 5mStarfall Tactics · Nov 2, 2026");
  await expect(recs.nth(1)).toContainText("Most play in a day6h 50m");
  await expect(recs.nth(2)).toContainText("1 day");
  await expect(recs.nth(3)).toContainText("1,200");
  await expect(card(page).locator(".chips span")).toHaveText([
    "1,000+ hours played",
    "500+ achievements",
    "1+ game completed",
    "100+ hours in Starfall Tactics",
  ]);
  await page.click('#f-platform button:text-is("Steam")');
  await expect(card(page)).toHaveCount(0); // records span every platform
  await noErrors(page);
});

test("partial records, milestones only, and nothing yet", async ({ page }) => {
  const partial = {
    records: { longest_streak: { value: 3, unit: "days", day: "2026-11-20" } },
    milestones: { total_hours: 0, achievements: 0, completed_games: 2 },
    top_game: { level: 0, game: null },
  };
  await open(page, { data: data((d) => (d.summary.records = partial)) });
  await expect(card(page).locator(".rec")).toHaveText(["Longest streak3 daysNov 20, 2026"]);
  await expect(card(page).locator(".chips span")).toHaveText(["2+ games completed"]);
  await open(page, {
    data: data((d) => (d.summary.records = { records: {}, milestones: {}, top_game: { level: 10, game: null } })),
  });
  await expect(card(page).locator(".rec")).toHaveCount(0);
  await expect(card(page).locator(".chips span")).toHaveText(["10+ hours in one game"]);
  await open(page, { data: data((d) => (d.summary.records = { records: {}, milestones: {}, top_game: null })) });
  await expect(card(page)).toHaveCount(0);
  await open(page, { data: data((d) => (d.summary.records = { records: { best_day: { value: 60, unit: "min" } } })) });
  await expect(card(page).locator(".rec .sub")).toHaveText([""]);
  await expect(card(page).locator(".chips")).toHaveCount(0);
});
