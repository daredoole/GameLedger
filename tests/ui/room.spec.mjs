import AxeBuilder from "@axe-core/playwright";
import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const room="#game-room";
const launch=page=>page.click(".room-launch");
const selection=page=>page.locator(".room-report select");
const fixture=()=>data(d=>{
  const live=d.summary.live[0];
  live.start=live.end-3600;
  live.device="Deck";
  const session={...live,start:live.start-8400,end:live.start-1200,original_end:live.start-600};
  d.sessions["371"]=[session,{...live,open:1}, {...session,name:null,game_id:"missing",start:session.start-4000,end:session.start-3500}];
  d.game["steam/900001"].achievements=[
    {name:"<b>Dock</b>",unlocked:1,unlocked_at:session.start},
    {name:"Excluded",unlocked:1,unlocked_at:session.end},
    {name:"Never",unlocked:0,unlocked_at:session.start},
    {name:"Signal",unlocked:1,unlocked_at:live.start},
    {name:null,unlocked:1,unlocked_at:live.end-1},
  ];
  d.games.find(g=>g.id===live.game_id).hero=["http://img.test/art"];
});

test("simulated presets and energy estimates stay local and use corrected intervals",async({page})=>{
  await open(page,{views:true,data:fixture(),config:{currency:"USD"}});
  const start=await page.evaluate(()=>window.calls.length);
  await launch(page);
  await expect(page.locator("#modal")).toBeHidden();
  const panel=page.locator(room);
  await expect(panel).toContainText("Simulation only");
  await expect(panel).toContainText("Now playing · Steam · Deck");
  await expect(panel.locator(".room-caption b")).toHaveText("1h 0m");
  await expect(panel.locator(".room-screen img")).toBeVisible();
  await expect(panel.locator(".room-awards")).toContainText("2 achievements");
  await expect(panel.locator(".room-awards")).toContainText("Signal");
  const presets=panel.locator(".room-presets button");
  await presets.last().click();
  await expect(presets.last()).toHaveAttribute("aria-pressed","true");
  await expect(panel.locator(".room-profile")).toHaveText("Headphones");
  await expect(panel.locator(".room-levels output")).toHaveText(["15%","10%","40%"]);
  await panel.getByRole("slider",{name:"Volume"}).press("Home");
  await expect(panel.locator(".room-levels output").nth(1)).toHaveText("0%");
  await presets.nth(1).click();
  await expect(panel.locator(".room-levels output")).toHaveText(["35%","25%","100%"]);
  const watts=panel.getByLabel("Average power (W)"),rate=panel.getByLabel("Price per kWh");
  const cost=panel.locator(".room-energy output");
  await watts.fill("400");await rate.fill("0.25");
  await expect(cost).toHaveText("0.4 kWh · $0.10");
  await watts.fill("");await expect(cost).toHaveText("Check the power and price.");
  await watts.fill("400");await rate.fill("-1");await expect(cost).toHaveText("Check the power and price.");
  await rate.fill("0.25");
  await selection(page).selectOption({index:1});
  await expect(cost).toHaveText("0.8 kWh · $0.20");
  await expect(panel.locator(".room-awards")).toContainText("1 achievement");
  await expect(panel.locator(".room-awards")).toContainText("<b>Dock</b>");
  await expect(panel.locator(".room-awards b")).toHaveCount(0);
  await expect(panel).not.toContainText("Excluded");
  await page.clock.runFor(61000);
  await expect(cost).toHaveText("0.8 kWh · $0.20");
  await selection(page).selectOption({index:2});
  await expect(panel.locator(".room-caption")).toContainText("Unknown game");
  await expect(panel.locator(".room-awards")).toContainText("Unlocks unavailable.");
  await selection(page).selectOption({index:0});
  await panel.getByText("Wall display").click();
  await expect(panel.locator(".room-controls")).toBeHidden();
  await panel.getByText("Back to controls").click();
  await expect(watts).toHaveValue("400");
  await page.keyboard.press("Escape");
  await expect(page.locator(".room-launch")).toBeFocused();
  await launch(page);
  await expect(watts).toHaveValue("320");
  await panel.getByRole("button",{name:"Close"}).click();
  const calls=await page.evaluate(n=>window.calls.slice(n).map(m=>m.type),start);
  expect([...new Set(calls)].sort()).toEqual(["game_ledger/game","game_ledger/summary"]);
  await noErrors(page);
});

test("the wall follows changes, skips unclosed history and handles unavailable artwork and empty sessions",async({page})=>{
  const d=fixture();
  delete d.summary.live;
  d.sessions["371"]=d.sessions["371"].filter(s=>s.name);
  d.games.find(g=>g.id==="900001").hero=["http://img.test/bad-art"];
  await open(page,{data:d,views:true});
  await launch(page);
  await expect(page.locator(".room-screen img")).toHaveCount(0);
  await expect(page.locator(".room-caption b")).toHaveText("2h 0m");
  await page.click(".room-header button");
  await page.evaluate(()=>{
    const d=window.__GL__.data;
    d.summary.live=[{...d.sessions["371"][1],name:"Racing",game_id:"1A2B3C4D",platform:"xbox"}];
  });
  await page.clock.runFor(61000);
  await expect(page.locator(".room-caption strong")).toHaveText("Racing");
  await page.evaluate(()=>{
    const d=window.__GL__.data;
    d.sessions["371"].push({...d.summary.live[0],open:0});
    delete d.summary.live;
  });
  await page.clock.runFor(61000);
  await expect(page.locator(".room-caption span")).toContainText("Session recap · Xbox");
  await expect(page.locator(".room-caption strong")).toHaveText("Racing");
  await page.evaluate(()=>{window.__GL__.data.sessions["371"]=[];});
  await page.clock.runFor(245000);
  await expect(page.locator(".room-caption")).toContainText("No sessions yet");
  await page.keyboard.press("Escape");
  await launch(page);
  await expect(page.locator(".room-energy")).toBeHidden();
  await expect(selection(page)).toBeDisabled();
  await noErrors(page);
});

test("phone room controls stay usable in German, in light mode and with reduced motion",async({page})=>{
  await page.setViewportSize({width:320,height:700});
  await page.emulateMedia({reducedMotion:"reduce"});
  await open(page,{views:true,language:"de",themes:{darkMode:false},data:fixture()});
  await launch(page);
  await expect(page.locator(".room-header")).toContainText("Spielzimmer");
  const panel=page.locator(room);
  const scan=async()=>{
    expect(await panel.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
    const {violations}=await new AxeBuilder({page}).include(room).withTags(["wcag2a","wcag2aa","wcag21aa","wcag22aa"]).analyze();
    expect(violations.map(v=>[v.id,v.nodes.map(n=>n.target)])).toEqual([]);
  };
  await scan();
  await page.click(".room-header button");
  await scan();
  await noErrors(page);
});

test("an old unlock response cannot overwrite a new selection and live play updates without losing the preset",async({page})=>{
  const d=fixture();
  await open(page,{views:true,data:d,delay:{game:8000}});
  await launch(page);
  await page.evaluate(()=>{window.__GL__.delay.game=0;});
  await selection(page).selectOption({index:1});
  await expect(page.locator(".room-awards")).toContainText("Dock");
  await page.clock.runFor(8100);
  await expect(page.locator(".room-awards")).not.toContainText("Signal");
  await selection(page).selectOption({index:0});
  await page.getByRole("button",{name:"Late night"}).click();
  await page.evaluate(()=>{window.__GL__.data.summary.live[0].end+=60;});
  await page.clock.runFor(61000);
  await expect(page.locator(".room-caption b")).toHaveText("1h 1m");
  await expect(page.locator(".room-levels output")).toHaveText(["15%","10%","40%"]);
  await noErrors(page);
});

test("a selected recap stays on the wall when it leaves the newest 100 sessions",async({page})=>{
  const d=fixture();
  const [prior]=d.sessions["371"];
  d.sessions["371"]=Array.from({length:100},(_,i)=>({
    ...prior,name:"Session "+i,start:prior.start-i*9000,end:prior.end-i*9000,
  }));
  await open(page,{data:d,views:true});
  await launch(page);
  await selection(page).selectOption({index:100});
  await expect(page.locator(".room-caption strong")).toHaveText("Session 99");
  await page.click(".room-header button");
  await page.evaluate(()=>{
    const d=window.__GL__.data;
    d.sessions["371"].push({...d.summary.live[0],open:0});
    delete d.summary.live;
  });
  await page.clock.runFor(61000);
  await expect(page.locator(".room-caption strong")).toHaveText("Session 99");
  await page.click(".room-header button");
  await expect(selection(page).locator("option:checked")).toContainText("Session 99");
  await noErrors(page);
});

test("the filtered wall switches to a closed Steam recap while Xbox stays live",async({page})=>{
  const d=fixture();
  d.summary.live.push({...d.summary.live[0],platform:"xbox",name:"Racing",game_id:"1A2B3C4D"});
  await open(page,{data:d,views:true});
  await page.selectOption("#platform-choice","steam");
  await launch(page);
  await page.evaluate(()=>{
    const d=window.__GL__.data;
    const finished=d.summary.live.shift();
    d.sessions["371"][1]={...finished,open:0,end:finished.end+120};
  });
  await page.clock.runFor(61000);
  await expect(page.locator(".room-caption span")).toContainText("Session recap · Steam");
  await expect(page.locator(".room-caption b")).toHaveText("1h 2m");
  await noErrors(page);
});
