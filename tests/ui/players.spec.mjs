// Households: the player switcher, per-player data and the signed-in person's own stats.
import { calls, data, expect, noErrors, open, test } from "./fixtures.mjs";

const ME = "entry-me";
const ALEX = "entry-alex";
const PLAYERS = [
  { entry_id: ME, name: "Player One", picture: null, user_id: "u-me" },
  { entry_id: ALEX, name: "Alex", picture: "/custom_components/game_ledger/brand/icon.png", user_id: "u-alex" },
];
const switcher = (page) => page.locator("#players");
const button = (page, name) => switcher(page).getByRole("button", { name });

function household(edit) {
  const mine = data((d) => Object.assign(d.summary, { players: PLAYERS, player: ME }));
  const alex = data((d) => {
    Object.assign(d.summary, { players: PLAYERS, player: ALEX });
    d.games = d.games.filter((g) => g.platform === "psn");
    if (edit) edit(d);
  });
  return { data: mine, players: { [ME]: mine, [ALEX]: alex } };
}

test("one player shows no switcher and sends no player", async ({ page }) => {
  await open(page);
  await expect(switcher(page)).toBeHidden();
  expect((await calls(page, "summary"))[0]).toEqual({ type: "game_ledger/summary" });
  await noErrors(page);
});

test("switching players loads their data and is remembered", async ({ page }) => {
  await open(page, household());
  await expect(switcher(page)).toBeVisible();
  await expect(button(page, "Player One")).toHaveAttribute("aria-pressed", "true");
  await expect(button(page, "Player One").locator(".pav")).toHaveText("P");
  await expect(button(page, "Alex").locator("img.pav")).toHaveAttribute("src", "/custom_components/game_ledger/brand/icon.png");
  await expect(page.locator("#library .tile")).toHaveCount(12);

  await button(page, "Alex").click();
  await expect(button(page, "Alex")).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#library .tile")).toHaveCount(3);
  expect((await calls(page, "games")).at(-1)).toEqual({ type: "game_ledger/games", entry_id: ALEX });
  expect(await page.evaluate(() => localStorage.gsPlayer)).toBe(ALEX);
  const before = (await calls(page, "summary")).length;
  await button(page, "Alex").click(); // already showing: nothing reloads
  expect((await calls(page, "summary")).length).toBe(before);

  await open(page, household()); // a new visit keeps the choice
  await expect(button(page, "Alex")).toHaveAttribute("aria-pressed", "true");
  await noErrors(page);
});

test("the signed-in person opens on their own stats", async ({ page }) => {
  await open(page, { ...household(), user: { id: "u-alex" } });
  await expect(button(page, "Alex")).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#library .tile")).toHaveCount(3);
  expect(await page.evaluate(() => localStorage.gsPlayer)).toBeUndefined(); // a default, not a choice

  await open(page, { ...household(), user: { id: "u-me" } });
  await expect(button(page, "Player One")).toHaveAttribute("aria-pressed", "true");
  await open(page, { ...household(), user: { id: "u-guest" } });
  await expect(button(page, "Player One")).toHaveAttribute("aria-pressed", "true");
  await noErrors(page);
});

test("a removed player falls back to the first", async ({ page }) => {
  await open(page, { ...household(), storage: { gsPlayer: "entry-gone" } });
  await expect(button(page, "Player One")).toHaveAttribute("aria-pressed", "true");
  expect(await page.evaluate(() => localStorage.gsPlayer)).toBeUndefined();
  await noErrors(page);
});

test("quick switches end on the last choice", async ({ page }) => {
  await open(page, household());
  // Both switches start before either answers, however slowly the browser clicks.
  await page.evaluate(() => {
    window.__GL__.delay = { games: 5000 };
  });
  await button(page, "Alex").click();
  await button(page, "Player One").click();
  await page.clock.runFor(6000);
  await expect(button(page, "Player One")).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#library .tile")).toHaveCount(12);
  await noErrors(page);
});

test("player pictures: unsafe ones are not loaded, broken ones fall back", async ({ page }) => {
  const players = [
    { entry_id: ME, name: "  ", picture: "javascript:alert(1)", user_id: null },
    { entry_id: ALEX, name: "", picture: "/missing.png", user_id: null },
    { entry_id: "entry-3", name: null, picture: null, user_id: null },
  ];
  const d = data((x) => Object.assign(x.summary, { players, player: ME }));
  await open(page, { data: d, players: { [ME]: d, [ALEX]: d } });
  await expect(switcher(page).locator("button").first().locator(".pav")).toHaveText("?");
  await expect(switcher(page).locator("img")).toHaveCount(0); // unsafe skipped, broken replaced
  await expect(switcher(page).locator("button").nth(1).locator("span.pav")).toHaveText("?");
  await expect(switcher(page).locator("button").nth(2).locator(".pav")).toHaveText("?");
  await noErrors(page);
});

test("a player that fails to load after a newer switch is ignored", async ({ page }) => {
  const h = household();
  delete h.players[ALEX]; // Alex was removed meanwhile: their requests fail, slowly
  await open(page, { ...h, mount: false });
  await page.evaluate(() => { window.__GL__.delay = Object.fromEntries(["summary", "games", "daily", "timeline", "recent", "sessions", "friends"].map((k) => [k, 400])); window.mount(); });
  await page.clock.runFor(1000);
  // Both switches start before either answers, however slowly the browser clicks.
  await page.evaluate(() => { for (const k of Object.keys(window.__GL__.delay)) window.__GL__.delay[k] = 5000; });
  await button(page, "Alex").click();
  await button(page, "Player One").click();
  await page.clock.runFor(6000);
  await expect(button(page, "Player One")).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#library .tile")).toHaveCount(12);
  expect(await page.evaluate(() => localStorage.gsPlayer)).toBe(ME);
  await noErrors(page);
});

test("switching players mid-edit stops the old selection without writing to the new player",async({page})=>{
  await open(page,{...household(),views:true,delay:{set_notes:850}});
  await page.click("[aria-controls=collection]");
  await page.click("#manage");
  await page.locator("#library > button").nth(0).click();
  await page.locator("#library > button").nth(1).click();
  await page.selectOption("#bulk-action","=backlog");
  await page.click("#bulk-save");
  await button(page,"Alex").click();
  await expect(button(page,"Alex")).toHaveAttribute("aria-pressed","true");
  await page.clock.runFor(1200);
  expect(await calls(page,"set_notes")).toMatchObject([{entry_id:ME}]);
  await expect(page.locator("#bulk")).toBeHidden();
  await noErrors(page);
});

test("a pending board move stays with the original player",async({page})=>{
  await open(page,{...household(),views:true,delay:{set_notes:3000}});
  await page.click("[aria-controls=collection]");
  await page.click("#board");
  const first=page.locator("[data-lane=backlog] select").first();
  await first.selectOption("completed");
  await page.keyboard.press("Escape");
  await button(page,"Alex").click();
  await expect(button(page,"Alex")).toHaveAttribute("aria-pressed","true");
  await page.clock.runFor(3100);
  expect(await calls(page,"set_notes")).toMatchObject([{entry_id:ME,status_only:true}]);
  await noErrors(page);
});

test("switching players while a save is pending keeps conflicts with the original player", async ({ page }) => {
  await open(page, { ...household(), user: { id: "viewer" }, delay: { save_preferences: 3000 } });
  await page.evaluate(k => { window.userData[k] = { version: 8, q: "Starfall" }; }, "game_ledger_library_" + ME);
  await page.fill("#q", "Velocity");
  await button(page, "Alex").click();
  await page.clock.runFor(3100);
  await expect(button(page, "Alex")).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator("#review-settings")).toBeHidden();
  await expect(page.locator("#q")).toHaveValue("");
  await button(page, "Player One").click();
  await expect(page.locator("#review-settings")).toBeVisible();
  await expect(page.locator("#q")).toHaveValue("Velocity");
  await noErrors(page);
});

for(const [label,type,name,text] of [
  ["Steam process log","import_steam_log","log.txt","[2025-03-04 14:00:00] log"],
  ["GameActivity files","import_game_activity","12345678-0000-0000-0000-000000000001.json",
    JSON.stringify({Items:[{DateSession:"2025-03-04T14:00:00Z",ElapsedSeconds:1800}]})],
  ["PC history file","import_days","history.json",
    JSON.stringify({format:"gameledger-days-1",rows:[["steam","123","2025-03-04",1800]]})],
]){
  test(`leaving Settings while reading the ${label} cancels before preview`, async ({page})=>{
    const home=household();
    home.data.summary.playnite=true;
    await open(page,{...home,user:{id:"u-me",is_admin:true}});
    await page.click("#prefs");
    await page.evaluate(()=>{
      const read=File.prototype.text;
      File.prototype.text=async function(){
        const value=await read.call(this);
        await new Promise(resolve=>{window.finishReading=resolve;});
        return value;
      };
    });
    const input=page.getByLabel(label);
    await input.setInputFiles({name,mimeType:name.endsWith("txt")?"text/plain":"application/json",buffer:Buffer.from(text)});
    await page.waitForFunction(()=>!!window.finishReading);
    await page.keyboard.press("Escape");
    await expect(page.locator("#settings")).toBeHidden();
    if(type!=="import_steam_log"){
      await button(page,"Alex").click();
      await expect(button(page,"Alex")).toHaveAttribute("aria-pressed","true");
    }
    if(type==="import_days")await page.click("#prefs");
    await page.evaluate(()=>window.finishReading());
    expect(await calls(page,type)).toHaveLength(0);
    await noErrors(page);
  });
}

test("reopening Settings drops the earlier file and accepts a fresh preview for the selected player", async ({page})=>{
  const home=household(d=>{
    d.import_steam_log={added:1,overlapping:0,not_in_library:0,matched:["Orbit Golf"]};
  });
  await open(page,{...home,user:{id:"admin",is_admin:true}});
  await button(page,"Alex").click();
  await expect(button(page,"Alex")).toHaveAttribute("aria-pressed","true");
  await page.click("#prefs");
  await page.evaluate(()=>{
    const read=File.prototype.text;
    File.prototype.text=async function(){
      File.prototype.text=read;
      await new Promise(resolve=>{window.finishReading=resolve;});
      return "first log";
    };
  });
  const input=page.getByLabel("Steam process log");
  const file={name:"log.txt",mimeType:"text/plain",buffer:Buffer.from("fresh log")};
  await input.setInputFiles(file);
  await page.waitForFunction(()=>!!window.finishReading);
  await page.keyboard.press("Escape");
  await page.click("#prefs");
  await page.evaluate(()=>window.finishReading());
  await input.setInputFiles(file);
  await expect(page.locator(".confirm-import")).toBeVisible();
  await expect(page.locator("#settings")).toContainText("Orbit Golf");
  expect(await calls(page,"import_steam_log")).toMatchObject([{entry_id:ALEX,preview:true,text:"fresh log"}]);
  await page.keyboard.press("Escape");
  await noErrors(page);
});
