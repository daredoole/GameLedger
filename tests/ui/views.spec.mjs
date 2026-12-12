import { data, expect, noErrors, open, test, keepCoverage } from "./fixtures.mjs";

const go = async (page, view) => {
  await page.locator("[aria-controls="+view+"]").click();
  await expect(page.locator(".wrap")).toHaveAttribute("data-view", view);
  await expect(page.locator("#"+view)).toBeVisible();
};
const fit = async page => expect(await page.evaluate(() => document.documentElement.scrollWidth-innerWidth)).toBeLessThanOrEqual(1);

test("mobile destinations stay clickable above cards and layout changes are reversible", async ({page})=>{
  await page.setViewportSize({width: 360,height:780});
  await open(page,{views:true});
  await expect(page.locator("#season")).toBeVisible();
  await page.click("#season");
  await expect(page.locator("#wrapped")).toBeVisible();
  await page.keyboard.press("Escape");
  for(const view of ["cabinet","collection","friends-card","activity","hero"]){
    await go(page,view);
    await fit(page);
    if(view!=="activity")await expect(page.locator("#highlights")).toBeHidden();
  }
  await page.selectOption("#platform-choice","steam");
  await go(page,"collection");
  await expect(page.locator("#library .xbox")).toHaveCount(0);
  await expect(page.locator("#bulk")).toBeHidden();
  await page.selectOption("#platform-choice","all");
  await page.click("#prefs");
  const mode=page.getByLabel("Show all sections on one page");
  await mode.check();
  await expect(page.locator("#hero")).toBeVisible();
  await expect(page.locator("#collection")).toBeVisible();
  await mode.uncheck();
  await page.keyboard.press("Escape");
  await expect(page.locator("#collection")).toBeHidden();
  await noErrors(page);
});

test("collections, stars, pins and filters survive reload and bulk statuses apply only to selected games",async({page})=>{
  await open(page,{views:true});
  await go(page,"collection");
  const tiles=page.locator("#library > button");
  const select=async op=>{
    await tiles.first().click();
    await page.selectOption("#bulk-action",op);
    await page.click("#bulk-save");
  };
  await page.click("#manage");
  await tiles.first().click();
  await tiles.first().click();
  await expect(page.locator("#bulk-save")).toBeDisabled();
  await select("star");
  await select("pin");
  await select("=backlog");
  await expect(page.locator("#bulk-output")).toHaveText("Saved");
  expect(await page.evaluate(()=>window.calls.filter(c=>c.type.endsWith("/set_notes")))).toMatchObject([{status_only:true,status:"backlog"}]);
  await tiles.first().click();
  await page.selectOption("#bulk-action","new");
  await expect(page.locator("#bulk-save")).toBeDisabled();
  await page.fill("#new-name","Weekend");
  await page.click("#bulk-save");
  await page.selectOption("#shelves","@Weekend");
  await expect(tiles).toHaveCount(1);
  await expect(tiles.first()).toContainText("◆ ★");
  await page.fill("#q","Velocity");
  await keepCoverage(page);
  await page.reload();
  await go(page,"collection");
  await expect(page.locator("#q")).toHaveValue("Velocity");
  await expect(page.locator("#shelves")).toHaveValue("@Weekend");
  await page.click("#manage");
  await select("-@Weekend");
  await page.click("#manage");
  await page.selectOption("#shelves","");
  await page.selectOption("#sort","least");
  await page.selectOption("#sort","oldest");
  await noErrors(page);
});

test("failed status edits leave selection available for retry",async({page})=>{
  await open(page,{views:true,fail:{set_notes:"denied"}});
  await go(page,"collection");
  await page.click("#manage");
  await page.locator("#library > button").first().click();
  await page.selectOption("#bulk-action","=playing");
  await page.click("#bulk-save");
  await expect(page.locator("#bulk-output")).toContainText("Could not save");
  await noErrors(page);
});

test("recaps, custom dates, timeline and zoom",async({page})=>{
  await open(page,{views:true});
  await go(page,"activity");
  await page.click("#timeline summary");
  await page.click("#older");
  await page.locator(".event:enabled").first().click();
  await expect(page.locator("#modal")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.click("#f-range [data-v='365']");
  await page.getByText("Compare periods").click();
  await expect(page.locator("#recap")).toContainText("Previous period");
  await page.click("#recap-1");
  await page.click("#recap-12");
  await page.fill("#date-start","2026-11-15");
  await page.fill("#date-end","2026-10-01");
  await page.click("#date-form [type=submit]");
  await expect(page.locator("#date-error")).toContainText("Choose");
  await page.fill("#date-end","2026-11-30");
  await page.click("#date-form [type=submit]");
  await expect(page.locator("#recap")).toContainText("Nov 30");
  await page.click("[data-section=daily] .expand");
  await expect(page.locator("#plot-view .window-label")).toContainText("Nov");
  await page.click("#plot-view .plus");
  await page.click("#plot-view .expand");
  await page.click("#f-range [data-v='7']");
  await expect(page.locator("#date-end")).toHaveValue("2026-12-09");
  await noErrors(page);
});

test("trophy cabinet and pins link to games and friends",async({page})=>{
  await open(page,{views:true,data:data(d=>{
    d.summary.rarest=[d.recent[0],{platform:"steam",game_id:"missing"}];
    d.games[0].ach_total=10;d.games[0].ach_unlocked=9;
  })});
  await go(page,"cabinet");
  await page.locator("#cabinet .pick-game").first().click();
  await expect(page.locator("#modal")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.locator("#cabinet .ach").first().click();
  const pin=page.locator("#modal .ach-list .pin").first();
  await pin.click();
  await expect(pin).toHaveText("Unpin");
  await page.keyboard.press("Escape");
  await keepCoverage(page);
  await page.reload();
  await go(page,"cabinet");
  await page.locator("#cabinet section").first().locator(".ach").click();
  await pin.click();
  await expect(pin).toHaveText("Pin achievement");
  await page.keyboard.press("Escape");
  await page.locator("#cabinet .tools-line button").first().click();
  await expect(page.locator("#modal")).toBeVisible();
  await noErrors(page);
});

test("time limit offers the next recorded fit and never silently includes unknown lengths",async({page})=>{
  await open(page,{views:true,data:data(d=>{
    d.sessions[371]=[{platform:d.games[0].platform,game_id:d.games[0].id,start:d.generated_at-1500,end:d.generated_at}];
  })});
  await page.selectOption("#pick-time","15");
  await expect(page.locator("#pick-results .pick-game")).toHaveCount(0);
  await page.getByText("Try 30 min").click();
  await expect(page.locator("#pick-results")).toContainText("25m");
  await noErrors(page);
});

test("local filters recover from stale storage and hidden pages have a fallback",async({page})=>{
  const key=JSON.stringify(["glLibrary",null,null]);
  await open(page,{views:true,storage:{[key]:JSON.stringify({show:"old",lists:[null,[1],["bad",null]]}),glLook:JSON.stringify({off:["hero"]})}});
  await expect(page.locator("#activity")).toBeVisible();
  await go(page,"collection");
  await expect(page.locator("#show")).toHaveValue("played");
  await go(page,"friends-card");
  await page.selectOption("#platform-choice","epic");
  await expect(page.locator("#activity")).toBeVisible();
  await noErrors(page);
});

test("changing platform while browsing friends returns home when the list is empty",async({page})=>{
  await open(page,{views:true,user:{id:"demo"}});
  await go(page,"friends-card");
  await page.selectOption("#platform-choice","epic");
  await expect(page.locator("#hero")).toBeVisible();
  await noErrors(page);
});

test("chart dates follow achievement history and a saved pin outside recent unlocks survives",async({page})=>{
  const d=data(x=>{
    x.recent=[];
    const a=x.game["steam/900001"].achievements[0];
    a.name=null;
  });
  await open(page,{views:true,data:d});
  await page.click("#hero .game-link");
  await page.locator("#modal .ach-list .pin").first().click();
  await page.keyboard.press("Escape");
  await go(page,"cabinet");
  await expect(page.locator("#cabinet section").first()).toContainText("Achievement");
  await go(page,"activity");
  await page.click("#f-range [data-v=all]");
  await page.click("[data-section=achievements] .expand");
  await expect(page.locator("#plot-view .window-label")).not.toBeEmpty();
  await noErrors(page);
});

test("damaged browser preferences and a missing platform recover to usable defaults",async({page})=>{
  const key=JSON.stringify(["glLibrary",null,null]);
  await open(page,{views:true,storage:{[key]:"{broken",gsPlatform:"missing",gsRange:"invalid"}});
  await expect(page.locator("#platform-choice")).toHaveValue("all");
  await go(page,"collection");
  await expect(page.locator("#show")).toHaveValue("played");
  await expect(page.locator("#library > button")).toHaveCount(12);
  await go(page,"activity");
  await expect(page.locator("#f-range [aria-pressed=true]")).toHaveText("30D");
  await noErrors(page);
});
