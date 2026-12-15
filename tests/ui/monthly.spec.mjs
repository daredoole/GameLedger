import { data, expect, noErrors, open, test, tvController } from "./fixtures.mjs";

const active = "#wrapped .wr-slide[data-active]";
const start = async (page, fixture) => {
  await open(page, { views: true, data: fixture });
  await page.click("[aria-controls=activity]");
  await page.click("#story");
};
const row = (day, minutes, extra = {}) => ({ day, minutes, platform: "steam", id: "900001", name: "Starfall Tactics", ...extra });

test("monthly Wrapped compares matching dates and returns to the same goals", async ({ page }) => {
  const fixture = data(d => {
    d.daily[371] = [row("2026-10-22", 60), row("2026-11-09", 120), row("2026-11-10", 900), row("2026-12-02", 45, { src: "imported" }),
      row("2026-12-05", 20), row("2026-12-06", 15, { id: "900002", name: "Neon Drift" }),
      row("2026-12-06", 500, { est: true })];
  });
  await start(page, fixture);
  await page.fill(".goal-form .search", "Explore the cave");
  await page.click(".goal-form button");
  await page.getByRole("checkbox", { name: "Explore the cave" }).check();
  await page.click(".month-watch");
  const slide = page.locator(active);
  await expect(slide).toContainText("1h 20m");
  await expect(slide).toContainText("2h 0m (−40m)");
  await expect(slide).toContainText("Nov 9, 2026");
  await page.keyboard.press("ArrowRight");
  await expect(slide).toContainText("Starfall Tactics");
  await expect(slide).toContainText("Neon Drift");
  await page.keyboard.press("ArrowRight");
  await expect(slide.locator(".peak")).toHaveText("2");
  await page.keyboard.press("End");
  await expect(slide).toContainText("Goals completed · 1 of 1");
  await page.keyboard.press("Escape");
  await expect(page.locator(".month-watch")).toBeFocused();
  await expect(page.getByRole("checkbox", { name: "Explore the cave" })).toBeChecked();
  await page.getByRole("button", { name: "Previous month" }).click();
  await page.click(".month-watch");
  await expect(slide).toContainText("November 2026");
  await expect(slide).toContainText("17h 0m");
  await expect(slide).toContainText("+16h 0m");
  await page.getByRole("button", { name: "Close Wrapped" }).click();
  await page.getByRole("button", { name: "Previous month" }).click();
  await page.getByRole("button", { name: "Previous month" }).click();
  await expect(page.locator(".month-watch")).toHaveCount(0);
  await noErrors(page);
});

test("a sparse month on a phone shows a fallback cover and respects platform and motion", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 750 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await start(page, data(d => {
    d.daily[371] = [row("2026-12-01", 5, { name: null, id: "gone" }), row("2026-12-03", 70, { platform: "xbox" })];
    d.timeline = [];
  }));
  await page.keyboard.press("Escape");
  await page.selectOption("#platform-choice", "steam");
  await page.click("#story");
  await page.click(".month-watch");
  await expect(page.locator(active)).toContainText("5m");
  await expect(page.locator(active)).not.toContainText("Previous period");
  await expect(page.locator(".wr-month .wr-slide")).toHaveCount(3);
  const frame = page.locator(".wr-month .wr-slides");
  await frame.dispatchEvent("touchstart", { touches: [{ identifier: 1, clientX: 210, clientY: 220 }] });
  await frame.dispatchEvent("touchend", { changedTouches: [{ identifier: 1, clientX: 50, clientY: 210 }] });
  await expect(page.locator(active)).toContainText("Unknown game");
  await expect(page.locator(active + " .wr-visual")).toHaveCSS("animation-name", "none");
  await page.click(".wr-month .wr-next");
  expect(await page.locator("#wrapped").evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0);
  await noErrors(page);
});

const archive = () => data(d => {
  d.summary.history_years = [2026, 2024, 2019];
  d.summary.pc_history = [
    {day:"2019-10-01",platform:"steam",seconds:71,games:1},
    {day:"2019-10-01",platform:"epic",seconds:119,games:1},
    {day:"2024-02-29",platform:"steam",seconds:3600,games:1},
  ];
  d.daily[371]=[];
  d.daily[9200]=[
    row("2019-10-01",71/60,{src:"imported",pc_seconds:71}),
    row("2019-10-01",119/60,{id:"abc",platform:"epic",src:"imported",pc_seconds:119}),
    row("2021-02-01",125,{est:true}),
    row("2024-02-29",60,{src:"imported",pc_seconds:3600}),
    row("2026-11-01",20),
  ];
  d.game["steam/900001"].daily=d.daily[9200].filter(r=>r.platform==="steam");
  d.sessions[9200]=[];
  d.recent=[];d.history=[];
});

test("imported days remain reachable from the default range without inventing session times",async({page})=>{
  await page.setViewportSize({width:320,height:710});
  await start(page,archive());
  const month=page.locator(".month-picker");
  await expect(month.locator("option")).toHaveCount(4);
  await month.selectOption("2019-10");
  await expect(page.locator(".month-feature")).toContainText("3m");
  await page.click(".month-watch");
  await expect(page.locator(active)).toContainText("October 2019");
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  const pc=page.locator("#pc-history");
  await expect(pc).toContainText("2 dates · 1:03:10");
  await pc.click();
  await expect(page.locator("#f-est [data-v=off]")).toHaveAttribute("aria-pressed","true");
  await expect(page.locator("#date-start")).toHaveValue("2019-10-01");
  await expect(page.locator("#date-end")).toHaveValue("2024-02-29");
  await expect(page.locator("#recap")).toContainText("1h 3m");
  await expect(page.locator("#timeline .pc-day")).toHaveCount(3);
  await expect(page.locator("#timeline .pc-day").first()).toContainText("Feb 29, 2024");
  await expect(page.locator("#timeline .event-row")).toHaveCount(0);
  await page.fill("#timeline input","nothing here");
  await page.clock.runFor(350);
  await expect(page.locator("#events")).toHaveText("None.");
  await page.fill("#timeline input","starfall");
  await page.clock.runFor(350);
  await page.selectOption("#platform-choice","steam");
  await expect(pc).toContainText("2 dates · 1:01:11");
  await expect(page.locator("#timeline .pc-day")).toHaveCount(2);
  await page.locator("#timeline .pc-day").last().click();
  await expect(page.locator("#modal")).toBeVisible();
  const days=page.locator("#modal .pc-days");
  await expect(days.locator("summary")).toContainText("2 days · 1:01:11");
  await days.locator("summary").press("Enter");
  await expect(days.locator("time")).toHaveText(["Feb 29, 2024","Oct 1, 2019"]);
  await expect(days.locator("b")).toHaveText(["1:00:00","0:01:11"]);
  await expect(days.locator("button")).toBeHidden();
  expect(await days.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
  await page.keyboard.press("Escape");
  await page.click("#story");
  await expect(page.locator(".month-nav")).toContainText("October 2019");
  await page.locator(".monthly article button").first().click();
  await expect(page.locator("#kpis")).toContainText("1m");
  await expect(page.locator("#kpis .kpi").nth(1)).toContainText("1");
  await expect(page.locator("#timeline .pc-day")).toHaveCount(1);
  await expect(page.locator("#heat-window")).toContainText("2019");
  await expect(page.locator("#heat rect[role=button]")).toHaveCount(1);
  await noErrors(page);
});

test("retry older monthly history and ignore a late response when closed",async({page})=>{
  await open(page,{views:true,data:archive()});
  await page.click("[aria-controls=activity]");
  await page.evaluate(()=>window.__GL__.fail.daily=true);
  await page.click("#story");
  const retry=page.getByRole("button",{name:"Retry"});
  await expect(retry).toBeVisible();
  await page.evaluate(()=>{window.__GL__.fail.daily=false;window.__GL__.delay.daily=500;});
  await retry.click();
  await page.keyboard.press("Escape");
  await page.clock.runFor(700);
  await expect(page.locator("#studio")).toBeHidden();
  await noErrors(page);
});

test("monthly ranking combines store editions and removes simultaneous time from session lengths",async({page})=>{
  const fixture=data(d=>{
    d.daily[371]=[row("2026-12-01",40),row("2026-12-02",35,{name:"Starfall Tactics®: Complete Edition",platform:"xbox",id:"b"})];
    const start=Date.parse("2026-12-01T17:00Z")/1000;
    d.sessions[371]=[
      {start,end:start+600,platform:"xbox",excluded:true},
      {start,end:start+3600,platform:"steam",credited_start:start+1200},
      {start,end:start+1200,platform:"xbox",credited_start:start+1200},
    ];
  });
  await start(page,fixture);
  await expect(page.locator(".month-feature")).toContainText("Most played · Starfall Tactics · 1h 15m");
  await expect(page.locator(".month-feature")).toContainText("Median session · 40m");
  await page.click(".month-watch");
  await page.keyboard.press("ArrowRight");
  await expect(page.locator(active)).toContainText("Steam + Xbox");
  await noErrors(page);
});

test("game history reveals measured PC dates in batches and preserves the reader's place",async({page})=>{
  const fixture=data(d=>{
    d.game["steam/900001"].daily=Array.from({length:13},(_,i)=>
      row("2020-01-"+String(i+1).padStart(2,"0"),1,{src:"imported",pc_seconds:60}));
  });
  await open(page,{route:"/game/steam/900001",data:fixture});
  const days=page.locator("#modal .pc-days");
  await expect(days.locator("summary")).toContainText("13 days · 0:13:00");
  await expect(days.locator("li")).toHaveCount(0);
  await days.locator("summary").click();
  await expect(days.locator("li")).toHaveCount(12);
  await days.locator("button").press("Enter");
  await expect(days.locator("li").last()).toBeFocused();
  await expect(days.locator("li").last()).toContainText("Jan 1, 2020");
  await days.locator("summary").click();
  await days.locator("summary").click();
  await expect(days.locator("li")).toHaveCount(13);
  await expect(days.locator("button")).toBeHidden();
  await noErrors(page);
});

test("TV mode moves through monthly Wrapped and returns to the month", async ({page})=>{
  await open(page,{views:true,data:data(d=>d.daily[371]=[row("2026-12-02",45)])});
  const press=await tvController(page);
  await page.click("#television");
  await page.click("[aria-controls=activity]");
  await page.click("#story");
  await page.click(".month-watch");
  const slide=page.locator(active);
  await expect(slide).toContainText("45m");
  await press(15);
  await expect(slide).toContainText("Starfall Tactics");
  await press(14);
  await expect(slide).toContainText("45m");
  await press(1);
  await expect(page.locator(".month-watch")).toBeFocused();
  await expect(page.locator("#television")).toHaveAttribute("aria-pressed","true");
  await noErrors(page);
});
