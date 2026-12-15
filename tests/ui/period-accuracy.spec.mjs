// Use seconds to catch rounding per source and per day.
import {calls,data,expect,noErrors,open,test} from "./fixtures.mjs";

function evidence(){
  return data(d=>{
    const game={day:"2026-12-07",platform:"steam",id:"900001",name:"Starfall Tactics"};
    const rows=[
      {...game,minutes:60.25,pc_seconds:3615,src:"imported"},
      {...game,day:"2026-12-06",minutes:10,est:true,kind:"month"},
      {...game,day:"2026-12-05",minutes:4,est:true,kind:"evidence"},
      {...game,day:"2026-10-03",minutes:800},
      {...game,platform:"xbox",id:"2",minutes:29.75},
    ];
    d.daily={371:rows,9200:rows};
    d.summary.estimates={undated:{steam:300,xbox:60}};
    d.adjustments=[
      {platform:"steam",day:"2026-12-07",kind:"excluded",seconds:130},
      {platform:"steam",day:"2026-12-06",kind:"excluded_estimate",seconds:11},
      {platform:"steam",day:"2026-12-06",kind:"overlap",seconds:675},
      {platform:"xbox",day:"2026-12-07",kind:"overlap",seconds:300},
      {platform:"xbox",day:"2025-12-07",kind:"excluded",seconds:9000},
    ];
  });
}
const openReport=page=>page.click("#explain-period");
const section=page=>page.locator(".time-proof");
const numbers=page=>section(page).locator(".part b");

test("explain total separates included time, exclusions and undated balances across filters",async({page})=>{
  await open(page,{views:true,data:evidence()});
  await page.click("[aria-controls=activity]");
  expect(await calls(page,"adjustments")).toHaveLength(0);
  await openReport(page);
  await expect(section(page).locator("strong")).toHaveText("1h 44m");
  await expect(numbers(page)).toHaveText(["1:30:00","1:00:15","0:14:00","0:10:00","0:02:21","0:00:11","0:16:15","6:00:00"]);
  await expect(section(page).locator(".part").nth(2)).toContainText("Estimated");
  await expect(section(page).locator("h3 + [role=status]")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.selectOption("#platform-choice","steam");
  await page.click('#f-est [data-v=off]');
  await openReport(page);
  await expect(section(page).locator("strong")).toHaveText("1h 0m");
  await expect(section(page).locator("h3 + .part")).toContainText("Estimated");
  await expect(numbers(page)).toHaveText(["1:00:15","1:00:15","0:14:00","0:10:00","0:02:21","0:00:11","0:11:15","5:00:00"]);
  await page.keyboard.press("Escape");
  await page.fill("#date-start","2026-12-07");
  await page.fill("#date-end","2026-12-07");
  await page.click("#date-form [type=submit]");
  await expect(page.locator("#recap b")).toHaveText("Dec 7, 2026 – Dec 7, 2026");
  await openReport(page);
  await expect(numbers(page)).toHaveText(["1:00:15","1:00:15","0:00:00","0:02:10","0:00:00","5:00:00"]);
  expect((await calls(page,"adjustments")).map(m=>m.days)).toEqual([371,371,9200]);
  await noErrors(page);
});

test("explain total handles empty history, unavailable estimates and a failed adjustments read",async({page})=>{
  await page.setViewportSize({width:320,height:680});
  await open(page,{fail:{adjustments:true},data:data(d=>{
    d.daily[371]=[]; d.summary.estimates=null; d.adjustments=[];
  })});
  await openReport(page);
  await expect(section(page)).toContainText("Exclusions could not load.");
  await expect(section(page).locator("strong")).toHaveText("0m");
  await expect(section(page).locator(".time-split")).toHaveCount(0);
  await page.evaluate(()=>window.__GL__.fail.adjustments=false);
  await page.getByRole("button",{name:"Retry"}).click();
  await expect(numbers(page)).toHaveText(["0:00:00","0:00:00","0:00:00","0:00:00","—"]);
  expect(await page.locator("#studio .studio-scroll").evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
  await noErrors(page);
});
