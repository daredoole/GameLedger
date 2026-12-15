// History navigation uses the player's recorded dates, independent of device time.
import {data,expect,noErrors,open,test} from "./fixtures.mjs";

const launch=page=>page.click("#explore-history");
const day=(page,key)=>page.locator(`[data-day="${key}"]`).and(page.locator(".chron-grid button"));
const month=(page,n)=>page.locator(".chron-year button").nth(n-1);
const selected=page=>page.locator(".chron-grid [aria-pressed=true]");
const detail=page=>page.locator(".chron-detail");
const focus=page=>page.locator(".chron-nav select");
const at=s=>Date.parse(s)/1000;
const row=(day,minutes,extra={})=>({day,minutes,name:"Starfall Tactics",id:"900001",platform:"steam",...extra});

function fixture(){
  return data(d=>{
    d.summary.tz="America/Los_Angeles";
    const game=d.games.find(g=>g.platform==="steam"&&g.id==="900001");
    const stamp=at("2024-03-01T07:30:00Z");
    d.games=[
      {...game,minutes:800,last_played:stamp},
      {...game,id:"copy",platform:"xbox",minutes:400,last_played:stamp},
      {...game,id:"alt",name:"Harbor",minutes:50,last_played:at("2024-03-02T06:00:00Z")},
      {...game,id:"app",excluded:true,last_played:stamp},
      {...game,id:"unused",minutes:0,last_played:stamp},
      {...game,id:"old",minutes:3,last_played:at("1999-12-31T00:00:00Z")},
      {...game,id:"never",minutes:3,last_played:null},
    ];
    d.daily[9200]=[
      row("2000-01-01",180),row("2029-01-01",100),
      row("2024-02-25",20,{name:null,id:"gone",src:"imported"}),
      row("2024-02-29",60.25,{pc_seconds:3615,src:"imported"}),
      row("2024-02-29",12,{est:true,kind:"month",id:"2"}),
      row("2024-03-01",7,{est:true,kind:"evidence",name:"Harbor",id:"alt"}),
      row("2024-03-01",30,{name:"<img src=x>",id:"other",platform:"xbox"}),
      row("2024-03-02",11,{est:true,kind:"evidence"}),
      row("2026-11-02",15),
    ];
    d.timeline=[
      {day:"2024-02-29",platform:"steam",count:2},
      {day:"2024-01-15",platform:"xbox",count:1},
      {day:"2024-03-01",platform:"xbox",count:1},
      {day:"1999-05-01",platform:"steam",count:9},
      {day:"2028-01-15",platform:"xbox",count:10},
    ];
  });
}

test("year, month and day separate measured time, estimates, copy gaps and unlocks",async({page})=>{
  await open(page,{views:true,data:fixture()});
  await page.click("[aria-controls=activity]");
  await launch(page);
  const totals=page.locator(".chron-totals strong");
  await expect(focus(page)).toHaveValue("2026");
  await expect(totals).toHaveText(["15m","0m","0"]);
  await expect(month(page,12)).toBeEnabled();
  await expect(day(page,"2026-11-02")).toHaveAttribute("aria-pressed","true");
  await expect(page.locator(".chronicle")).not.toContainText("null");
  const next=page.getByRole("button",{name:"Next gap"});
  await next.click();
  await expect(selected(page)).toHaveAttribute("data-day","2024-01-15");
  await expect(totals).toHaveText(["1h 50m","30m","3"]);
  await expect(detail(page)).toContainText("Xbox · 1 achievement · No measured time");
  await next.click();
  await expect(selected(page)).toHaveAttribute("data-day","2024-02-29");
  await expect(detail(page)).toContainText("PC play history · 1:00:15");
  await expect(detail(page)).toContainText("Steam Replay monthly total, days estimated");
  await expect(detail(page)).toContainText("Xbox · Last played · No measured time");
  await expect(detail(page).locator(".chron-award")).toHaveText("Steam · 2 achievements");
  await expect(page.locator(".chron-grid button")).toHaveCount(29);
  await expect(page.locator(".chron-sum b")).toHaveText("1h 20m");
  await expect(page.locator(".chron-sum span")).toHaveText("~12m estimated");
  await page.locator(".chron-game").first().click();
  await expect(page.locator("#modal")).toBeVisible();
  await page.keyboard.press("Escape");
  await next.click();
  await expect(detail(page)).toContainText("Steam · Estimated · Last played");
  await expect(detail(page)).toContainText("<img src=x>");
  await expect(detail(page).locator(".chron-game")).toHaveCount(2);
  await expect(detail(page).locator("img[src=x]")).toHaveCount(0);
  await day(page,"2024-03-02").click();
  await expect(selected(page)).toBeFocused();
  await expect(detail(page).locator(".chron-note")).toHaveCount(0);
  await month(page,2).press("Enter");
  await expect(month(page,2)).toBeFocused();
  await day(page,"2024-02-25").click();
  await expect(detail(page)).toContainText("Unknown game");
  await expect(detail(page)).toContainText("imported history");
  await expect(page.locator(".chron-game")).toBeDisabled();
  await day(page,"2024-02-26").press("Space");
  await expect(detail(page)).toContainText("No known activity");
  await month(page,4).click();
  await expect(selected(page)).toHaveAttribute("data-day","2024-04-01");
  await focus(page).selectOption("2025");
  await expect(totals).toHaveText(["0m","0m","0"]);
  await focus(page).selectOption("2026");
  await month(page,12).click();
  await expect(day(page,"2026-12-10")).toBeDisabled();
  await page.keyboard.press("Escape");
  await expect(page.locator("#explore-history")).toBeFocused();
  await expect(page.locator("#f-range [aria-pressed=true]")).toHaveText("30D");
  await noErrors(page);
});

test("tracked platform filter uses the cached full history and ignores other platforms",async({page})=>{
  await open(page,{data:fixture()});
  await page.click('#f-est button:text-is("Tracked only")');
  await page.click('#f-platform [data-v=steam]');
  await page.click('#f-range [data-v=all]');
  await expect(page.locator("#date-start")).toHaveValue("2000-01-01");
  await launch(page);
  await expect(page.locator(".chron-nav")).toContainText("Steam · Tracked only");
  await focus(page).selectOption("2024");
  await expect(page.locator(".chron-totals strong")).toHaveText(["1h 20m","1"]);
  await expect(page.locator(".chron-game")).toHaveText(/Last played/);
  await expect(page.locator(".chron-nav button")).toBeDisabled();
  await month(page,2).click();
  await expect(detail(page).locator(".chron-note")).toHaveCount(0);
  await expect(detail(page)).not.toContainText("Estimated");
  await expect(page.locator(".chron-game")).toHaveCount(1);
  expect(await page.evaluate(()=>window.calls.filter(m=>m.type==="game_ledger/daily"&&m.days===9200).length)).toBe(1);
  await noErrors(page);
});

test("an empty history handles an invalid time zone, loading errors and closing during retry",async({page})=>{
  await open(page,{data:data(d=>{
    d.games=[];d.timeline=[];d.daily[9200]=[];d.summary.tz="Missing/Zone";
  })});
  await page.evaluate(()=>window.__GL__.fail.daily=true);
  await launch(page);
  await expect(page.locator("#studio [role=alert]")).toHaveText("History could not load.");
  await page.evaluate(()=>{window.__GL__.fail.daily=false;window.__GL__.delay={daily:500};});
  await page.getByRole("button",{name:"Retry"}).click();
  await expect(page.locator("#studio [role=status]")).toHaveText("Loading");
  await page.keyboard.press("Escape");
  await page.clock.runFor(600);
  await expect(page.locator("#studio")).not.toBeVisible();
  await launch(page);
  await expect(detail(page)).toContainText("No known activity");
  await expect(page.locator(".chron-nav button")).toBeHidden();
  await noErrors(page);
});

for(const [zone,bound,expected] of [
  ["Pacific/Kiritimati","min","2001-10-03"],
  ["Pacific/Honolulu","max","2026-12-08"],
]){
  test("custom range respects the home "+bound+" date while travelling",async({page})=>{
    const d=fixture();
    d.summary.tz=zone;
    if(bound==="max")d.summary.now=at("2026-12-09T06:20:00Z");
    await open(page,{data:d});
    const limit=await page.locator("#date-start").getAttribute(bound);
    await page.fill("#date-start",limit);
    await page.fill("#date-end",limit);
    await page.click("#date-form [type=submit]");
    await expect(page.locator("#trend .empty")).toBeVisible();
    await launch(page);
    await expect(selected(page)).toHaveAttribute("data-day",expected);
    if(bound==="min"){
      await expect(month(page,9)).toBeDisabled();
      await month(page,10).click();
      await expect(selected(page)).toHaveAttribute("data-day",expected);
      await expect(day(page,"2001-10-02")).toBeDisabled();
    }
    await noErrors(page);
  });
}

for(const language of ["en","de","fr","es"]){
  test("history explorer fits a phone in "+language,async({page})=>{
    await page.setViewportSize({width:320,height:640});
    await open(page,{data:fixture(),locale:{language}});
    await launch(page);
    await focus(page).selectOption("2024");
    await month(page,2).click();
    await day(page,"2024-02-29").click();
    await expect(detail(page)).toBeInViewport();
    expect(await page.locator("#studio .studio-scroll").evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
    await noErrors(page);
  });
}
