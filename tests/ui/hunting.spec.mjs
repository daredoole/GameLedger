import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const user={id:"hunter"}, key="game_ledger_library_default";
const base={platform:"steam",game_id:"900001",game:"Starfall Tactics"};
const first={...base,ach_id:"one",name:"Observatory",unlocked:0,description:"Secret room",icon_url:"http://img.test/secret",rarity:52};
const second={...base,ach_id:"two",name:"Beacon",unlocked:false,rarity:22};
const fixture=()=>data(d=>{
  d.game["steam/900001"].achievements=[first,second,
    {...base,ach_id:"three",name:"Landing",unlocked:1,unlocked_at:Date.parse("2026-03-10T12:00Z")/1000},
    {...base,ach_id:"four",name:"Dock",unlocked:1,unlocked_at:Date.parse("2026-05-10T12:00Z")/1000},
    {...base,ach_id:"five",name:"Signal",unlocked:1}];
  d.summary.rarest=[{...base,name:"Dawn",rarity:0.5,ach_id:"six"},{...base,name:"Dusk",rarity:4.4,ach_id:"seven"},
    {...base,game_id:"missing",name:"Gone",rarity:1}];
});
const cabinet=page=>page.click("[aria-controls=cabinet]");
const home=page=>page.click("[aria-controls=hero]");
const game=page=>page.click("#hero .game-link");
const close=page=>page.keyboard.press("Escape");
const goals=page=>page.evaluate(k=>window.userData[k].goals,key);

test("a hunting plan follows a pinned copy to Home, prioritizes objectives and protects spoilers",async({page})=>{
  await page.setViewportSize({width:320,height:740});
  await open(page,{user,views:true,data:fixture()});
  await game(page);
  const progress=page.locator(".hunt-progress");
  await expect(progress.locator(".hunt-ring")).toHaveText("60%");
  await expect(progress.locator("output")).toContainText("May 2026 · +1 · 2/5");
  await progress.getByRole("slider").press("Home");
  await expect(progress.locator("output")).toContainText("Mar 2026 · +1 · 1/5");
  await page.locator("#modal .spoiler-switch input").check();
  await expect(page.locator("#modal .ach-list .locked b")).toHaveText(["Hidden achievement","Hidden achievement"]);
  await expect(page.locator("#modal .ach-hi")).not.toContainText("Secret room");
  await expect(page.locator("#modal .ach-list .locked img")).toHaveCount(0);
  const pins=page.locator("#modal .ach-list .locked .pin");
  await pins.first().click();await pins.last().click();
  await close(page);
  await expect(page.locator("#hunt-track")).toContainText("Hidden achievement");
  await page.keyboard.press("Control+k");
  await page.locator("#find-dlg input").fill("Observatory");
  await page.clock.runFor(300);
  await expect(page.locator("#find-list")).not.toContainText("Observatory");
  await close(page);
  await cabinet(page);
  const plans=page.locator(".hunt-actions").getByText("Hunting plan");
  await plans.last().click();
  const plan=page.locator(".hunt-plan");
  await expect(plan.locator("h3")).toHaveText("Hidden achievement");
  await plan.locator("textarea").fill("Find <b>two</b> parts");
  await plan.locator("input").check();
  await plan.locator("button").click();
  await expect(page.locator(".hunt-panel")).not.toContainText("two");
  await page.locator(".hunt-panel .spoiler-switch input").uncheck();
  await expect(page.locator(".hunt-card").first()).toContainText("Find <b>two</b> parts");
  expect((await goals(page))[0].ach_id).toBe("two");
  await home(page);
  await expect(page.locator("#hunt-track")).toContainText("Beacon");
  await expect(page.locator("#hunt-track")).toContainText("Find <b>two</b> parts");
  await page.click(".hunt-focus");
  await expect(pins.last()).toBeFocused();
  await expect(page.locator("#modal .ach-list")).toContainText("Secret room");
  await close(page);
  await cabinet(page);
  await plans.first().click();
  await plan.locator("input").uncheck();
  await plan.locator("button").click();
  expect((await goals(page))[0].ach_id).toBe("one");
  await plans.last().click();
  await plan.locator("button").click();
  await page.locator(".hunt-actions").getByText("Unpin").first().click();
  await expect(page.locator(".hunt-card")).toHaveCount(1);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  await noErrors(page);
});

test("earned pins update from game details beyond recent history and stay separate by platform",async({page})=>{
  const d=fixture();
  d.recent=[{...base,ach_id:"recent",name:"Newest",unlocked_at:123}];
  const pins=[{...first,platform:"xbox",game_id:"missing"},first,second,{...base,ach_id:"recent",name:"Newest"}];
  d.game["steam/900001"].achievements=[{...first,unlocked:1,unlocked_at:123}];
  await open(page,{user,views:true,data:d,userData:{[key]:{goals:pins,version:7}}});
  await game(page);
  await expect(page.locator(".hunt-chart input")).toHaveCount(0);
  await expect.poll(async()=> (await goals(page))[1].unlocked).toBe(1);
  await close(page);
  await expect(page.locator("#hunt-track")).toContainText("Beacon");
  await cabinet(page);
  await expect(page.locator(".hunt-actions small")).toHaveText(["Unlocked","Locked","Unlocked"]);
  await page.locator(".hunt-actions").getByText("Hunting plan").click();
  await expect(page.locator(".hunt-plan input")).toBeChecked();
  await page.fill(".hunt-plan textarea","Return to the relay");
  await page.click(".hunt-plan button");
  const userData=await page.evaluate(()=>window.userData);
  d.recent=[];
  await open(page,{user,views:true,data:d,userData});
  await expect(page.locator("#hunt-track")).toContainText("Return to the relay");
  await cabinet(page);
  await expect(page.locator(".hunt-card").filter({hasText:"Newest"})).toContainText("Unlocked");
  await noErrors(page);
});

test("rare gallery filters ultra rare unlocks and opens the exact platform copy",async({page})=>{
  const d=fixture();
  d.game["steam/900001"].achievements=[first];
  await open(page,{user,views:true,data:d});
  await cabinet(page);
  await expect(page.locator(".rare-grid button")).toHaveCount(2);
  await page.click(".rare-gallery .btn");
  await expect(page.locator(".rare-grid button")).toHaveCount(1);
  await page.click(".rare-grid button");
  await expect(page.locator(".hunt-chart")).toHaveText("No dated unlocks yet.");
  await close(page);
  await page.click(".rare-gallery .btn");
  await expect(page.locator(".rare-grid button")).toHaveCount(2);
  d.summary.rarest=[{...base,name:"Dusk",rarity:4.4,ach_id:"seven"}];
  await open(page,{user,views:true,data:d});
  await cabinet(page);
  await page.click(".rare-gallery .btn");
  await expect(page.locator(".rare-grid")).toHaveText("None.");
  await noErrors(page);
});
