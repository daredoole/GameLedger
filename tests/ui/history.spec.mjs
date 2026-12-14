// Play history: admins add real Steam sessions from the Steam client's process log.
import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const ADMIN = { id: "u-admin", name: "Admin", is_admin: true };
const FILE = {
  name: "gameprocess_log.txt",
  mimeType: "text/plain",
  buffer: Buffer.from("[2026-10-01 20:00:00] log\n"),
};

const openLook = async (page) => {
  await page.getByRole("button", { name: "Settings" }).click();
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
  await expect(page.locator(".confirm-import")).toBeVisible();
  expect((await calls(page, "import_steam_log"))[0].preview).toBe(true);
  await page.click(".confirm-import");
  await expect(status(page)).toHaveText(
    /^Added 12 sessions from .+ · skipped 2 sessions already tracked, 1 session of tools or games not in your library\.$/,
  );
  const [sent] = await calls(page, "import_steam_log");
  expect(sent.text).toBe("[2026-10-01 20:00:00] log\n");
  expect(sent.time_zone).toBeTruthy();
  await expect.poll(async () => (await calls(page, "summary")).length).toBeGreaterThan(before);
  await noErrors(page);
});

test("a sync that changes import eligibility requires another preview", async ({ page }) => {
  const first = { added: 1, overlapping: 0, not_in_library: 1, revision: "a".repeat(64) };
  await open(page, { user: ADMIN, data: answer(first) });
  await openLook(page);
  const input = section(page).getByLabel("Steam process log");
  await input.setInputFiles(FILE);
  await expect(status(page)).toContainText("Ready to add 1");
  const before = (await calls(page, "summary")).length;
  await page.evaluate(() => { window.__GL__.data.import_steam_log = { conflict: true }; });
  await page.click(".confirm-import");
  await expect(status(page)).toContainText("History changed. Nothing was imported.");
  expect((await calls(page, "summary")).length).toBe(before);
  await expect(input).toBeEnabled();
  await page.evaluate(() => {
    window.__GL__.data.import_steam_log = { added: 2, overlapping: 0, not_in_library: 0, revision: "b".repeat(64) };
  });
  await input.setInputFiles(FILE);
  await expect(status(page)).toContainText("Ready to add 2");
  await page.click(".confirm-import");
  await expect(status(page)).toContainText("Added 2 sessions");
  expect(await calls(page, "import_steam_log")).toMatchObject([
    { preview: true }, { expected_preview: "a".repeat(64) },
    { preview: true }, { expected_preview: "b".repeat(64) },
  ]);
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
  await page.click(".confirm-import");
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

const goalsCard = (page) => page.getByRole("region", { name: "Goals" });

test("goals show progress with every platform", async ({ page }) => {
  const goals = {
    weekly_hours: { target: 10, current: 4.5, progress: 45, period: "2026-W50" },
    yearly_finished: { target: 12, current: 12, progress: 100, period: "2026" },
  };
  await open(page, { data: data((d) => (d.summary.goals = goals)) });
  const rows = goalsCard(page).locator(".goal");
  await expect(rows).toHaveCount(2);
  await expect(rows.nth(0)).toContainText("Play this week4.5 of 10 h45%");
  await expect(rows.nth(0)).not.toHaveClass(/done/);
  await expect(goalsCard(page).getByRole("progressbar", { name: "Play this week" })).toHaveAttribute(
    "aria-valuenow",
    "45",
  );
  await expect(rows.nth(1)).toContainText("Games finished in 202612 of 12Goal reached");
  await expect(rows.nth(1)).toHaveClass(/done/);
  await page.click('#f-platform button:text-is("Steam")');
  await expect(goalsCard(page)).toHaveCount(0);
  await noErrors(page);
});

test("goals hide without a target", async ({ page }) => {
  const only = {
    weekly_hours: { target: 0, current: 3, progress: null, period: "2026-W50" },
    yearly_finished: { target: 2, current: 1, progress: 50, period: "2026" },
  };
  await open(page, { data: data((d) => (d.summary.goals = only)) });
  await expect(goalsCard(page).locator(".goal")).toHaveText(["Games finished in 20261 of 250%"]);
  const none = { weekly_hours: { target: 0 }, yearly_finished: { target: 0 } };
  await open(page, { data: data((d) => (d.summary.goals = none)) });
  await expect(goalsCard(page)).toHaveCount(0);
  await open(page, { data: data((d) => (d.summary.goals = { weekly_hours: { target: 0 } })) });
  await expect(goalsCard(page)).toHaveCount(0);
  await open(page, { data: data((d) => delete d.summary.goals) });
  await expect(goalsCard(page)).toHaveCount(0);
  await noErrors(page);
});

test("GameActivity imports send only dated session fields and handle invalid files", async ({ page }) => {
  const fixture = data(d => {
    d.summary.playnite=true;
    d.summary.configured.steam=false;
    d.import_game_activity={added:1,overlapping:1,not_in_library:0,total_seconds:1800,revision:"a".repeat(64),
      matched:["Orbit Golf"],sample:[{name:"Orbit Golf",start:Date.parse("2025-02-04T18:15:00Z")/1000,seconds:1800}]};
  });
  await open(page,{user:ADMIN,data:fixture});
  await openLook(page);
  const input=page.getByLabel("GameActivity files");
  const result=page.locator("#settings section").filter({has:input}).getByRole("status");
  const Id="12345678-0000-0000-0000-000000000001";
  const item={DateSession:"2025-02-04T18:15:00Z",ElapsedSeconds:1800,Details:["private hardware data"]};
  const file=(Items,name="a.json")=>({name,mimeType:"application/json",buffer:Buffer.from(JSON.stringify({Id,Items}))});
  await input.setInputFiles([]);
  await input.setInputFiles([file([item,null,{...item,ElapsedSeconds:0}]),file([item],"b.json")]);
  await expect(result.locator("li strong")).toHaveText("Orbit Golf");
  await expect(result.locator("time")).toHaveAttribute("datetime","2025-02-04T18:15:00.000Z");
  await expect(result.locator("time")).toContainText("1:15:00");
  await expect(result.locator("li .elapsed")).toHaveText("0:30:00");
  await expect(input).toBeDisabled();
  await page.click(".confirm-import");
  await expect(result).toContainText("Added 1 · Already tracked 1");
  await expect(input).toBeEnabled();
  const sent=await calls(page,"import_game_activity");
  expect(sent[1].expected_preview).toBe("a".repeat(64));
  expect(sent[0].rows).toEqual([[Id,item.DateSession,1800],[Id,item.DateSession,1800]]);
  await page.evaluate(()=>window.__GL__.data.import_game_activity.added=0);
  await input.setInputFiles(file([item]));
  await expect(result).toContainText("Added 0");
  await input.setInputFiles(file([{}, {...item,ElapsedSeconds:1.5},{...item,ElapsedSeconds:86401}]));
  await expect(result).toContainText("No finished");
  await input.setInputFiles(file(null));
  await expect(result).toContainText("per-game JSON");
  await input.setInputFiles(file(Array(5001).fill(item)));
  await expect(result).toContainText("5,000 sessions");
  await input.setInputFiles({...file([]),buffer:Buffer.alloc(32000001)});
  await expect(result).toContainText("32 MB");
  expect(await calls(page,"import_game_activity")).toHaveLength(3);
  await noErrors(page);
  await open(page,{user:{id:"u-1",is_admin:false},data:fixture});
  await openLook(page);
  await expect(input).toHaveCount(0);
});

test("GameActivity checks the filename against the stored ID before sending a batch", async ({page}) => {
  const fixture=data(d=>{
    d.summary.playnite=true;
    d.import_game_activity={added:1,overlapping:0,not_in_library:0};
  });
  await open(page,{user:ADMIN,data:fixture});
  await openLook(page);
  const input=page.getByLabel("GameActivity files");
  const result=page.locator("#settings section").filter({has:input}).getByRole("status");
  const id="abcdef01-1111-2222-3333-444444444444";
  const other="abcdef02-1111-2222-3333-444444444444";
  const stamp="2026-01-05T17:35:00.0000000Z";
  const file=(name,Id)=>({name,mimeType:"application/json",buffer:Buffer.from(JSON.stringify({
    Id,Items:[{DateSession:stamp,ElapsedSeconds:120,Details:["private"]}],Name:"not sent"
  }))});
  const original=file(id+".json");
  await input.setInputFiles([original,file(other+".json",id)]);
  await expect(result).toContainText("does not match");
  await expect(result).toContainText(other+".json");
  for(const invalid of [file("renamed.json"),file(id),file(id+".json",17),file("a.json","bad-id")]){
    await input.setInputFiles(invalid);
    await expect(result).toContainText("per-game JSON");
  }
  await input.setInputFiles({...original,buffer:Buffer.from('{"Name":"private",invalid}')});
  await expect(result).toContainText("per-game JSON");
  await expect(result).not.toContainText("private");
  expect(await calls(page,"import_game_activity")).toHaveLength(0);
  await input.setInputFiles([original,file(other.toUpperCase()+".JSON",other)]);
  await page.click(".confirm-import");
  await expect(result).toContainText("Added 1");
  const sent=await calls(page,"import_game_activity");
  expect(sent).toHaveLength(2);
  for(const call of sent)expect(call.rows).toEqual([[id,stamp,120],[other,stamp,120]]);
  await noErrors(page);
});

test("review the destination and cancel either session import without a write", async ({page}) => {
  const d=answer({added:1,overlapping:2,not_in_library:3,found:6,matched:["Orbit Golf"]});
  Object.assign(d.summary,{player:"one",players:[{entry_id:"one",name:"Pilot"}],playnite:true});
  d.import_game_activity=d.import_steam_log;
  await open(page,{data:d,user:ADMIN});
  await page.click("#prefs");
  await page.getByLabel("Steam process log").setInputFiles(FILE);
  await expect(status(page)).toContainText("Pilot");
  await expect(status(page)).toContainText("Orbit Golf");
  await expect(status(page)).toContainText("Ready to add 1");
  await status(page).getByText("Cancel").click();
  await page.getByLabel("GameActivity files").setInputFiles({
    name:"game.json",mimeType:"application/json",
    buffer:Buffer.from(JSON.stringify({Id:"12345678-0000-0000-0000-000000000001",Items:[{DateSession:"2026-03-01T15:00:00Z",ElapsedSeconds:120}]}))
  });
  await expect(page.locator(".confirm-import")).toBeVisible();
  await page.keyboard.press("Escape");
  for(const k of ["import_game_activity","import_steam_log"])expect(await calls(page,k)).toMatchObject([{preview:true}]);
  await noErrors(page);
});

test("preview totals include unsampled sessions and preserve exact durations on a phone",async({page})=>{
  const title="<img src=x>"+"a".repeat(80);
  const sample=Array.from({length:10},(_,i)=>({name:title,start:1741518000+i*7200,seconds:3907}));
  const d=answer({added:11,overlapping:1,not_in_library:2,matched:[title,"Another game"],sample,total_seconds:39070+86400});
  await page.setViewportSize({width:320,height:740});
  await open(page,{user:ADMIN,data:d});
  await openLook(page);
  const input=page.getByLabel("Steam process log");
  await input.setInputFiles(FILE);
  const review=status(page).locator(".import-review");
  await expect(review).toContainText("New sessions · 10 of 11");
  await expect(review).toContainText("Total duration · 34:51:10");
  await expect(review.locator("li")).toHaveCount(10);
  await expect(review.locator("li .elapsed").first()).toHaveText("1:05:07");
  await expect(review.locator("li strong").first()).toHaveText(title);
  await expect(review.locator("img")).toHaveCount(0);
  await expect(status(page)).toContainText("Another game");
  expect(await review.evaluate(e=>e.scrollWidth<=e.clientWidth)).toBe(true);
  await expect(status(page).getByText("Cancel")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(review).toHaveCount(0);
  await expect(input).toBeEnabled();
  expect(await calls(page,"import_steam_log")).toMatchObject([{preview:true}]);
  await noErrors(page);
});

test("closing settings before preview finishes discards the result",async({page})=>{
  await open(page,{user:ADMIN,data:answer({added:1}),delay:{import_steam_log:400}});
  await page.click("#prefs");
  await page.getByLabel("Steam process log").setInputFiles(FILE);
  await page.keyboard.press("Escape");
  await page.clock.runFor(600);
  expect(await calls(page,"import_steam_log")).toMatchObject([{preview:true}]);
  await noErrors(page);
});

test("Steam Replay compares annual peaks separately from tracked records", async ({page})=>{
  const fixture=data(d=>{
    d.summary.steam_streaks=[{start:"2024-02-29",days:1},{start:"2025-05-28",days:8}];
    d.game["steam/900001"].steam_replay={first:"2020-12-31",streak:{start:"2025-05-28",days:4}};
  });
  await open(page,{data:fixture});
  const panel=page.getByRole("region",{name:"Steam Replay · Longest streaks"});
  const rows=panel.locator("li");
  await expect(rows).toHaveCount(2);
  await expect(rows.first()).toContainText(/2025May 28.*Jun 48 days/);
  await expect(rows.last()).toHaveText("2024Feb 291 day");
  expect(await rows.last().locator("i").evaluate(el=>el.style.width)).toBe("12.5%");
  await page.click("#hero .game-link");
  const info=page.locator("#modal .m-sessions");
  await expect(info).toContainText("Dec 31, 2020First played on Steam");
  await expect(info).toContainText(/4 daysSteam Replay streak · May 28.*31, 2025/);
  await page.keyboard.press("Escape");
  await page.click('#f-platform button:text-is("Xbox")');
  await expect(panel).toHaveCount(0);
  await page.click('#f-platform button:text-is("Steam")');
  await expect(panel).toBeVisible();
  await page.setViewportSize({width:320,height:700});
  await expect.poll(()=>panel.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
  await noErrors(page);
});

test("Steam Replay without streaks keeps the date and omits the empty chart", async ({page})=>{
  const fixture=data(d=>{
    d.summary.steam_streaks=[];
    d.game["steam/900001"].steam_replay={first:"2022-01-01",streak:null};
  });
  await open(page,{language:"de",data:fixture});
  await expect(page.locator(".replay-runs")).toHaveCount(0);
  await page.click("#hero .game-link");
  await expect(page.locator("#modal .m-sessions")).toContainText("Erstmals auf Steam gespielt");
  await expect(page.locator("#modal .m-sessions")).not.toContainText("Steam Replay");
  await noErrors(page);
});
