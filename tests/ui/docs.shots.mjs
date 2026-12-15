// Screenshots for the README, from the synthetic demo data. Run with `npm run screenshots`.
import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { serve } from "./site-server.mjs";
import { data, expect, open, test } from "./fixtures.mjs";

const ROOT = resolve(import.meta.dirname, "../..");
const DEMO = JSON.parse(readFileSync(join(ROOT, "tools/preview/demo.json"), "utf8"));
const OUT = (name) => join(ROOT, "docs/images", `${name}.png`); // tools/screenshots.sh turns them into WebP
const now = DEMO.generated_at * 1000;
const demo = (edit) => {
  const copy = structuredClone(DEMO);
  if (edit) edit(copy);
  return copy;
};

test("records and goals", async ({ page }) => {
  await open(page, { data: demo(), now });
  const highlights = page.locator("#highlights");
  await expect(highlights.locator(".records")).toBeVisible();
  await highlights.screenshot({ path: OUT("insights"), animations: "disabled" });
});

test("year on year", async ({ page }) => {
  await open(page, { data: demo(), now });
  const panel = page.locator("#mix").locator("xpath=..");
  await panel.scrollIntoViewIfNeeded();
  await expect(page.locator("#mix")).not.toBeEmpty();
  await panel.screenshot({ path: OUT("year-on-year"), animations: "disabled" });
});

test("unfinished recommendations", async ({ page }) => {
  await open(page, { data: demo(), now, views: true });
  await page.selectOption("#pick-mood", "unfinished");
  await page.selectOption("#pick-time", "60");
  const picks = page.locator("#picks");
  await expect(picks.locator(".pick-game").first()).toBeVisible();
  await picks.scrollIntoViewIfNeeded();
  await picks.locator("img").evaluateAll(images => Promise.all(images.map(img => img.decode())));
  await picks.screenshot({ path: OUT("unfinished"), animations: "disabled" });
});

test("wrapped highlight", async ({ page }) => {
  // A fresh demo in early January can be too short for a highlight.
  const fixture = data(d => {
    d.wrapped = { 2026: {
      year: 2026, partial: true, minutes: 1964, days_played: 13,
      top_games: [{ platform: "steam", game_id: "900001", name: "Starfall Tactics", minutes: 1964 }],
      months: [1964, ...Array(11).fill(0)], genres: [], achievements: 0, new_games: 1,
      story_seconds: Object.fromEntries(Array.from({ length: 13 }, (_, i) =>
        [`2026-01-${String(i + 1).padStart(2, "0")}`, (i === 12 ? 164 : 150) * 60])),
      previous_story_seconds: {},
    } };
  });
  await open(page, { data: fixture, now: Date.parse("2026-01-15T12:00Z") });
  await page.locator("#wrapped-open").click();
  const slide = page.locator('#wrapped [data-scene="highlight"]');
  const name = await slide.getAttribute("aria-label");
  await page.locator(`#wrapped .wr-track button[title="${name}"]`).click();
  await expect(slide).toHaveAttribute("data-active", "");
  await page.locator("#wrapped").screenshot({ path: OUT("wrapped-highlight"), animations: "disabled" });
});

test("wrapped video preview", async ({ page }) => {
  await open(page, { data: demo(), now });
  await page.locator("#wrapped-open").click();
  await page.locator("#wrapped .wr-track button").last().click();
  await page.getByRole("button", { name: "Preview video" }).click();
  await page.locator(".wr-film").screenshot({ path: OUT("wrapped-video"), animations: "disabled" });
});

test("wrapped accuracy", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 1280 });
  await open(page, { data: demo(), now });
  await page.locator("#wrapped-open").click();
  await page.getByRole("button", { name: "Data accuracy" }).click();
  await page.locator("dialog.audit").screenshot({ path: OUT("wrapped-accuracy"), animations: "disabled" });
});

test("wrapped", async ({ page }) => {
  await open(page, { data: demo(), now });
  await page.locator("#wrapped-open").click();
  await page.locator("#wrapped .wr-track button").last().click();
  const save = page.locator("#wrapped").getByRole("link", { name: "Save image" });
  await expect(save).toHaveAttribute("href", /^blob:/);
  // The share image itself, as people would post it.
  const download = page.waitForEvent("download");
  await save.click();
  await (await download).saveAs(OUT("wrapped"));
});

test("screen time", async ({ page }) => {
  const data = demo((d) => {
    Object.assign(d.summary.screen_time, {
      limit: 120,
      today_limit: 150,
      today: 140,
      remaining: 10,
      over_limit: false,
      free_day: true,
      bonus: 30,
      request: null,
      curfew_active: false,
    });
  });
  await open(page, { data, now });
  const hero = page.locator("#hero");
  await expect(hero.locator(".limit")).toBeVisible();
  await hero.screenshot({ path: OUT("screen-time"), animations: "disabled" });
});

test("Games, Library and game details on desktop and mobile", async ({ page }) => {
  const { missing, errors } = await serve(page, "tools/preview/demo.json");
  await page.clock.install({ time: now });
  await page.goto("http://site.test/demo/");
  await expect(page.locator("#library .tile")).toHaveCount(12);
  await page.addStyleTag({ content: ".demo-bar { display: none }" });
  const capture = async (name, target) => {
    await page.evaluate(async () => {
      await Promise.all([...document.images].filter(img => img.loading !== "lazy").map(img => img.decode()));
    });
    await target.screenshot({ path: OUT(name), animations: "disabled" });
  };
  await page.setViewportSize({ width: 1280, height: 1060 });
  await capture("overview", page);
  await page.click("#edit-showcase");
  const picks = page.locator(".exhibit-fields select");
  await picks.nth(0).selectOption("/game/steam/900001");
  await picks.nth(1).selectOption({ index: 3 });
  await picks.nth(2).selectOption("longest_streak");
  await page.click('#studio button:text-is("Save")');
  await expect(page.locator("#showcase .exhibit")).toHaveCount(3);
  await page.locator("#showcase").scrollIntoViewIfNeeded();
  await page.locator("#showcase img").evaluateAll(images => Promise.all(images.map(img => img.decode())));
  await capture("showcase", page.locator("#showcase"));
  await page.locator(".dayparts button").nth(2).click();
  await capture("picks", page.locator("#picks"));
  await page.locator(".dayparts button").nth(2).click();
  await page.locator("[aria-controls=collection]").click();
  await page.locator("#collection").scrollIntoViewIfNeeded();
  await capture("library", page.locator("#collection"));
  await page.locator("#library .tile", { hasText: "Starfall Tactics" }).click();
  await expect(page.locator(".m-actions .store-link")).toHaveCount(2);
  await page.fill("#objective", "Return to the observatory with the missing star map");
  await page.click(".next-time button");
  await capture("game", page.locator("#modal"));
  await page.locator("#modal .sessions button").first().click();
  await page.fill("#session textarea", "Found the missing star map behind the observatory.");
  await capture("session", page.locator("#session"));
  await page.keyboard.press("Escape");
  await page.locator("#modal .sessions button").nth(1).click();
  await page.click("#session .trim summary");
  await page.locator("#session .trim input").press("PageUp");
  await capture("session-preview", page.locator("#session"));
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator('#view [data-v="list"]').click();
  await page.locator("#collection").evaluate(el => el.scrollIntoView());
  await capture("phone", page);
  await page.locator("#board").click();
  await capture("backlog", page);
  await page.keyboard.press("Escape");
  await page.locator("[aria-controls=activity]").click();
  await page.setViewportSize({ width: 1758, height: 1000 });
  await expect(page.locator("#trend [role=slider]")).toBeVisible();
  await capture("period", page.locator("#period"));
  await page.click("#compare-play");
  await page.locator(".compare-controls fieldset").first().locator("select").first().selectOption("steam");
  await capture("comparison", page.locator("#studio"));
  await page.keyboard.press("Escape");
  await page.locator("#daily .bar-hit").nth(-2).click();
  await page.locator("[data-section=daily] .selection button").click();
  await capture("explorer", page.locator("#studio"));
  await page.keyboard.press("Escape");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.locator("#story").click();
  for (const goal of ["Finish the campaign", "Explore the new map"]) {
    await page.fill(".goal-form .search", goal);
    await page.getByRole("button", { name: "Add goal" }).click();
  }
  await page.getByRole("checkbox", { name: "Finish the campaign" }).check();
  await page.locator(".month-nav").scrollIntoViewIfNeeded();
  await expect(page.locator(".month-progress")).toContainText("1 of 2");
  await capture("month", page);
  await page.click(".month-watch");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("ArrowRight");
  await expect(page.locator(".wr-days .peak")).toBeVisible();
  await capture("monthly-wrapped", page.locator("#wrapped"));
  expect(missing).toEqual([]);
  expect(errors).toEqual([]);
});

test("a linked player reviews a correction before saving", async ({page})=>{
  const fixture=demo(d=>{
    d.summary.can_correct=true;
  });
  await open(page,{views:true,data:fixture,now,user:{id:"reader"}});
  await page.click("#hero .game-link");
  await page.locator("#modal .sessions button").nth(1).click();
  await page.click(".trim summary");
  await page.locator(".trim input").press("PageUp");
  await page.getByRole("button",{name:"Apply correction"}).click();
  await page.locator("#session").screenshot({path:OUT("session-correction"),animations:"disabled"});
});

test("achievement paths",async({page})=>{
  const game={platform:"steam",game_id:"900001",game:"Starfall Tactics"};
  const goals=[
    {...game,ach_id:"one",name:"First light",unlocked:1,unlocked_at:Date.parse("2026-09-02T12:00Z")/1000},
    {...game,ach_id:"two",name:"Restore the orbital relay",rarity:32.7,plan:"Take a scout ship through the northern pass."},
    {...game,ach_id:"three",name:"Chart every sector",rarity:8.4},
    {...game,ach_id:"four",name:"Return without a scratch",rarity:0.8},
  ];
  await page.setViewportSize({width:1200,height:1020});
  await open(page,{views:true,data:demo(),now,user:{id:"hunter"},userData:{game_ledger_library_default:{version:1,goals}}});
  await page.click("[aria-controls=cabinet]");
  const panel=page.locator(".hunt-panel");
  await expect(panel.locator(".hunt-card")).toHaveCount(4);
  await panel.scrollIntoViewIfNeeded();
  await panel.screenshot({path:OUT("achievement-path"),animations:"disabled"});
});

test("Achievement hunting and dated progress", async ({ page }) => {
  const { missing, errors } = await serve(page, "tools/preview/demo.json");
  await page.clock.install({ time: now });
  await page.setViewportSize({ width: 1280, height: 1040 });
  await page.goto("http://site.test/demo/");
  await page.click("#hero .game-link");
  const pins = page.locator("#modal .ach-list .locked .pin");
  for (let i = 0; i < 3; i++) await pins.nth(i).click();
  await page.locator(".hunt-progress").screenshot({ path: OUT("completion"), animations: "disabled" });
  await page.keyboard.press("Escape");
  await page.click("[aria-controls=cabinet]");
  await page.locator(".hunt-actions").getByRole("button", { name: "Hunting plan" }).first().click();
  await page.fill(".hunt-plan textarea", "Try the northern route with a scout ship.");
  await page.click(".hunt-plan button");
  await page.addStyleTag({ content: ".demo-bar,.top,.deck { display: none !important }" });
  await page.locator(".rare-grid img").evaluateAll(imgs => Promise.all(imgs.map(img => {
    img.loading = "eager";
    return img.decode();
  })));
  await page.locator("#cabinet").evaluate(el => el.scrollIntoView());
  await page.screenshot({ path: OUT("hunting"), animations: "disabled" });
  expect(missing).toEqual([]);
  expect(errors).toEqual([]);
});

test("Game room preview and wall display", async ({ page }) => {
  const { missing, errors } = await serve(page, "tools/preview/demo.json");
  await page.clock.install({ time: now });
  await page.setViewportSize({ width: 1440, height: 1060 });
  await page.goto("http://site.test/demo/");
  await page.click(".room-launch");
  await expect(page.locator(".room-awards svg")).toBeVisible();
  await page.locator(".room-picture img").evaluateAll(imgs => Promise.all(imgs.map(img => img.decode())));
  const dialog = page.locator("#game-room");
  await dialog.screenshot({ path: OUT("game-room"), animations: "disabled" });
  await page.click(".room-header button");
  await page.setViewportSize({ width: 1280, height: 720 });
  await dialog.screenshot({ path: OUT("wall-display"), animations: "disabled" });
  expect(missing).toEqual([]);
  expect(errors).toEqual([]);
});

test("Steam duration review", async ({page}) => {
  const row = {name:"Starfall Tactics",day:"2025-03-04",id:"17",logged:659,seconds:600};
  const data = demo(d => d.import_days = {
    added:0,seconds:0,unknown:0,existing:0,over_budget:1,sample:[],steam_limits:[row],
  });
  await open(page,{data,now,user:{id:"admin",is_admin:true}});
  await page.getByRole("button",{name:"Settings"}).click();
  const input=page.getByLabel("PC history file");
  await input.setInputFiles({name:"gameledger-history.json",mimeType:"application/json",
    buffer:Buffer.from(JSON.stringify({format:"gameledger-days-1",rows:[["steam",row.id,row.day,row.logged]]}))});
  await expect(page.getByRole("button",{name:"Review with Steam totals"})).toBeVisible();
  const section=page.locator("#settings section").filter({has:input});
  await section.screenshot({path:OUT("steam-duration-review"),animations:"disabled"});
});

test("Session clocks", async ({page}) => {
  const data=demo(d=>{
    d.summary.playnite=true;
    d.summary.tz="Asia/Tokyo";
    d.import_game_activity={added:1,overlapping:1,not_in_library:0,total_seconds:125,
      sample:[{name:"Starfield Run",start:1738689300,seconds:125}]};
  });
  await open(page,{data,now,user:{id:"admin",is_admin:true}});
  await page.getByRole("button",{name:"Settings"}).click();
  const input=page.getByLabel("GameActivity files");
  await input.setInputFiles(join(import.meta.dirname,"fixtures","gameactivity","6f2c1e0a-1b2c-4d5e-8f90-0123456789ab.json"));
  const section=page.locator("#settings section").filter({has:input});
  await expect(section.locator("time")).toContainText("Feb 5");
  await section.getByRole("status").screenshot({path:OUT("session-clocks"),animations:"disabled"});
});

test("Controller check", async ({page}) => {
  await open(page,{data:demo(),now,views:true});
  await page.evaluate(()=>{
    window.pad={buttons:[],axes:[0,0]};
    Object.defineProperty(navigator,"getGamepads",{value:()=>[window.pad]});
  });
  await page.click("#test-pad");
  for(const index of [0,1,12,13,14,15]){
    await page.evaluate(i=>window.pad.buttons={[i]:{pressed:true}},index);
    await page.clock.runFor(150);
  }
  await page.evaluate(()=>{window.pad.buttons=[];window.pad.axes=[0.76,-0.32];});
  await page.clock.runFor(150);
  const box=page.locator("#pad-check");
  await expect(box.locator(".pad-key[data-seen]")).toHaveCount(6);
  await box.screenshot({path:OUT("controller-check"),animations:"disabled"});
});

test("Browse all sessions", async ({page}) => {
  const titles=["Orbital Harbor","Sunrise Rally","Starfield Run"];
  const rows=Array.from({length:24},(_,i)=>[i%3,1738689300+i*86400,3600+i*107]);
  const data=demo(d=>{
    d.summary.playnite=true;
    d.summary.tz="America/New_York";
    d.import_game_activity={added:24,overlapping:1,not_in_library:0,
      total_seconds:rows.reduce((n,row)=>n+row[2],0),titles,
      sample:rows.slice(0,10).map(([i,start,seconds])=>({name:titles[i],start,seconds})),
      remaining:rows.slice(10)};
  });
  await open(page,{data,now,user:{id:"admin",is_admin:true}});
  await page.getByRole("button",{name:"Settings"}).click();
  const input=page.getByLabel("GameActivity files");
  await input.setInputFiles(join(import.meta.dirname,"fixtures","gameactivity","6f2c1e0a-1b2c-4d5e-8f90-0123456789ab.json"));
  const section=page.locator("#settings section").filter({has:input});
  await section.getByRole("button",{name:"Newest first"}).click();
  await expect(section.locator("time").first()).toContainText("Feb 27");
  await section.getByRole("status").screenshot({path:OUT("session-browser"),animations:"disabled"});
});

test("Wrapped share card", async ({ page }) => {
  const fixture = data(d => {
    d.wrapped = { 2026: {
      year: 2026, minutes: 6134, days_played: 82, achievements: 217, new_games: 7,
      top_games: [{platform:"steam",game_id:"900001",name:"Starfall Tactics",minutes:2400}],
      months: Array(12).fill(511), genres: [],
    } };
  });
  await open(page, { data: fixture });
  await page.click("#wrapped-open");
  await page.getByRole("button", {name:"Send Wrapped"}).click();
  const dialog = page.locator(".wr-send-dialog");
  await dialog.getByRole("checkbox").check();
  await dialog.screenshot({path: OUT("wrapped-share"),animations:"disabled"});
});

test("wrapped recovery sources", async ({page})=>{
  await page.setViewportSize({width:760,height:970});
  const data=demo(d=>{
    const year=new Date(now).getFullYear();
    d.wrapped[year].accuracy.missing=[
      {name:"Starfall Tactics",platform:"steam",game_id:"1",last_day:year+"-10-12"},
      {name:"Quiet Harbor",platform:"steam",game_id:"2",last_day:year+"-05-04"},
      {name:"Starfall Tactics",platform:"epic",game_id:"3",last_day:year+"-04-07"},
      {name:"Ember Vale",platform:"xbox",game_id:"4",last_day:year+"-02-15"},
    ];
  });
  await open(page,{data,now,user:{id:"admin",is_admin:true}});
  await page.locator("#wrapped-open").click();
  await page.getByRole("button",{name:"Data accuracy"}).click();
  const dialog=page.locator("dialog.audit");
  const heading=dialog.getByText("Missing durations");
  await heading.click();
  await heading.evaluate(el=>el.closest("details").scrollIntoView({block:"center"}));
  await dialog.screenshot({path:OUT("wrapped-recovery"),animations:"disabled"});
});

test("history explorer",async({page})=>{
  await page.setViewportSize({width:1200,height:1040});
  await open(page,{data:demo(),now});
  await page.click("#explore-history");
  await expect(page.locator(".chron-grid")).toBeVisible();
  await page.locator("#studio").screenshot({path:OUT("history-explorer"),animations:"disabled"});
});

test("explain total",async({page})=>{
  await page.setViewportSize({width:780,height:980});
  await open(page,{data:demo(),now});
  await page.click("#f-range [data-v=all]");
  await expect(page.locator("#f-range [aria-pressed=true]")).toHaveText("All");
  await page.click("#explain-period");
  await expect(page.locator(".time-proof [role=status] .part").first()).toBeVisible();
  await page.locator("#studio").screenshot({path:OUT("period-accuracy"),animations:"disabled"});
});

test("Library showcase", async ({page})=>{
  const games = demo(d=>d.games.forEach((g,i)=>{
    const id = String(i).padStart(2,"0");
    const assets = "http://ledger.test/docs/images/demo/";
    g.cover = [assets+"cover-"+id+".webp"];
    g.hero = [assets+(i===1?"starfall":"scene-"+id)+".webp"];
    g.price = [29.99,14.99,0,10,12.5,25][i] ?? null;
  }));
  const shelf = {version:1,lists:[["@Weekend picks",games.games.slice(0,8).map(g=>g.name.toLowerCase())]],current:"@Weekend picks",show:"all"};
  await open(page,{data:games,now,config:{currency:"USD"},user:{id:"collector"},userData:{game_ledger_library_default:shelf}});
  await page.click("#shelf-toggle");
  const panel=page.locator("#shelf-gallery");
  await panel.getByRole("button",{name:"Starfall Tactics"}).click();
  await panel.scrollIntoViewIfNeeded();
  await panel.locator("img").evaluateAll(images=>Promise.all(images.map(img=>img.decode())));
  await panel.screenshot({path:OUT("library-showcase"),animations:"disabled"});
});
