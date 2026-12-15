import { data, expect, noErrors, open, test } from "./fixtures.mjs";
import AxeBuilder from "@axe-core/playwright";

test.use({hasTouch:true});
const user={id:"hunter"},key="game_ledger_library_default";
const steam={platform:"steam",game_id:"900001",game:"Starfall Tactics"};
const xbox={platform:"xbox",game_id:"1A2B3C4D",game:"Velocity Circuit"};
const pin=(ach_id,name,rarity,other={})=>({...steam,ach_id,name,rarity,unlocked:0,...other});
const pins=[
  pin("a","First light",50,{plan:"Find the old bridge"}),
  pin("a","Last lap",3,xbox),
  pin("b","Keep watch",10,{unlocked:1,unlocked_at:1585000000}),
  pin("c","Signal fire",1),
  pin("d","Open water",null),
];
async function start(page,goals=pins,spoilers=false){
  await open(page,{views:true,user,userData:{[key]:{goals,version:10,spoilers}},data:data(d=>{
    d.recent=[];d.summary.rarest=[];
    d.game["steam/900001"].achievements=goals.filter(g=>g.platform==="steam");
  })});
  await page.click("[aria-controls=cabinet]");
}
const saved=page=>page.evaluate(k=>window.userData[k].goals.map(g=>[g.platform,g.ach_id]),key);
const path=page=>page.locator(".hunt-path").first();

test("a path moves only open pins, keeps the other edition in place and advances Home",async({page})=>{
  await start(page);
  await expect(page.locator(".hunt-path")).toHaveCount(2);
  const group=path(page);
  await expect(group.locator("progress")).toHaveAccessibleName("1 of 4 pins unlocked");
  await expect(group.locator(".path-next")).toHaveText("Next · First light");
  await expect(group.locator(".path-mark")).toHaveText(["1","✓","2","3"]);
  await expect(group.getByRole("button",{name:"Move up · First light"})).toBeDisabled();
  await expect(group.getByRole("button",{name:"Move down · Open water"})).toBeDisabled();
  await group.getByRole("button",{name:"Move down · First light"}).press("Enter");
  await expect(group.locator(".path-next")).toHaveText("Next · Signal fire");
  await expect(group.getByRole("button",{name:"Move down · First light"})).toBeFocused();
  await expect.poll(()=>saved(page)).toEqual([["steam","c"],["xbox","a"],["steam","b"],["steam","a"],["steam","d"]]);
  await expect(page.locator("#hunt-track")).toContainText("Signal fire");
  await group.getByRole("button",{name:"Move up · Open water"}).click();
  await expect(group.locator(".hunt-card b")).toHaveText(["Signal fire","Keep watch","Open water","First light"]);
  await group.getByRole("button",{name:"Move up · Open water"}).click();
  await expect(group.getByRole("button",{name:"Move down · Open water"})).toBeFocused();
  await expect(page.locator("#hunt-track")).toContainText("Open water");
  await group.getByRole("button",{name:"Unpin"}).first().click();
  await expect(page.locator("#hunt-track")).toContainText("Last lap");
  await expect(page.locator(".hunt-card .ach").first()).toBeFocused();
  await expect(page.locator(".hunt-path").last().locator(".path-next")).toHaveText("Next · Signal fire");
  await noErrors(page);
});

test("difficulty discloses the store rate and stays unknown with missing or unusable data",async({page})=>{
  await start(page,[pin("a","Alpine",100),pin("b","Forest",49),pin("c","Canyon",10),pin("d","Crossing",1),
    pin("e","Ocean",0),pin("f","Arch",null),pin("g","Gallery",101),pin("h","Bay",-1)]);
  await expect(path(page).locator(".hunt-rating strong")).toHaveText(["Difficulty · Lower","Difficulty · Moderate","Difficulty · High","Difficulty · Very high"]);
  await expect(path(page).getByText("Difficulty unknown",{exact:false})).toHaveCount(4);
  await expect(path(page).locator(".hunt-rating").nth(2)).toContainText("10% unlocked it");
  await page.locator(".hunt-method summary").click();
  await expect(page.locator(".hunt-method")).toContainText("optional content");
  await path(page).locator(".ach").first().click();
  await expect(page.locator(".ach-list .hunt-rating")).toHaveCount(8);
  await expect(page.locator(".ach-list .pin").first()).toBeFocused();
  await expect(page.locator(".ach-list .ach").first()).toContainText("100% unlocked it");
  await expect(page.locator(".ach-list")).not.toContainText("of players");
  await expect(page.locator(".ach-hi")).not.toContainText("Gallery");
  await noErrors(page);
});

test("completed paths have no next step and never borrow a platform's progress",async({page})=>{
  await start(page,[pin("a","First light",25,{unlocked:1}),pin("a","Last lap",25,{...xbox,unlocked:1})]);
  await expect(page.locator(".path-next")).toHaveText(["All pins unlocked","All pins unlocked"]);
  await expect(page.locator(".path-order,.hunt-method")).toHaveCount(0);
  await expect(page.locator("#hunt-track")).toBeHidden();
  await expect(path(page).locator("progress")).toHaveAttribute("value","1");
  await page.locator(".hunt-actions").last().getByText("Unpin").click();
  await page.locator(".hunt-actions").getByText("Unpin").click();
  await expect(page.locator("#cabinet .spoiler-switch input")).toBeFocused();
  await noErrors(page);
});

test("phone paths respect spoilers and have usable keyboard controls",async({page})=>{
  await page.setViewportSize({width:320,height:680});
  await start(page,pins,true);
  const panel=page.locator(".hunt-panel");
  await expect(panel).not.toContainText(/First light|Find the old bridge|Signal fire/);
  await expect(panel.getByRole("button",{name:/First light|Signal fire/})).toHaveCount(0);
  await expect(panel.getByText("Keep watch")).toBeVisible();
  expect(await panel.evaluate(el=>el.scrollWidth-el.clientWidth)).toBe(0);
  const {violations}=await new AxeBuilder({page}).include(".hunt-panel").withTags(["wcag2a","wcag2aa","wcag21aa","wcag22aa"]).analyze();
  expect(violations.map(v=>[v.id,v.nodes.map(n=>n.target)])).toEqual([]);
  await noErrors(page);
});

test("opening the exact game refreshes difficulty and earned steps without reversing an unlock",async({page})=>{
  const fixture=data(d=>{
    d.recent=[];d.summary.rarest=[];
    d.game["steam/900001"].achievements=[
      pin("a","First light",2),pin("b","Keep watch",0),pin("c","Signal fire",1,{unlocked:1}),pin("d","Open water",null)
    ];
  });
  const goals=pins.map(g=>({...g}));
  goals[0].tier="gold";
  goals[2].tier="legacy";
  await open(page,{views:true,data:fixture,user,userData:{[key]:{version:11,goals}}});
  await page.click("#hero .game-link");
  await expect(page.locator("#modal .ach-list")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.click("[aria-controls=cabinet]");
  const group=path(page);
  await expect(group.locator(".hunt-rating").first()).toContainText("2% unlocked it");
  await expect(group.locator(".path-score")).toContainText("2 of 4 pins unlocked");
  await expect(group.locator(".tier")).toHaveText(["Gold","legacy"]);
  await expect(group.locator(".path-next")).toHaveText("Next · First light");
  await expect.poll(()=>page.evaluate(k=>window.userData[k].goals[3].unlocked,key)).toBe(1);
  await noErrors(page);
});

test("German paths wrap long names and keep touch ordering on a narrow phone",async({page})=>{
  await page.setViewportSize({width:360,height:740});
  const goals=[pin("a","Donaudampfschifffahrtsgesellschaftskapitän",5.6),pin("b","Brücke",null),pin("c","Insel",50)];
  await open(page,{views:true,user,language:"de",userData:{[key]:{goals,version:10}},data:data(d=>{
    d.recent=[];d.summary.rarest=[];
  })});
  await page.click("[aria-controls=cabinet]");
  await expect(path(page).locator(".hunt-rating").first()).toContainText("5,6 %");
  await path(page).getByRole("button",{name:/Nach unten · Donau/}).tap();
  await expect(path(page).locator(".path-next")).toContainText("Brücke");
  await expect(path(page).getByRole("button",{name:/Nach unten · Donau/})).toBeFocused();
  expect(await path(page).evaluate(el=>el.scrollWidth-el.clientWidth)).toBe(0);
  await noErrors(page);
});

test("a locked rate refresh leaves account preferences alone",async({page})=>{
  const fixture=data(d=>{
    d.recent=[];d.summary.rarest=[];
    d.game["steam/900001"].achievements=[pin("a","First light",2)];
  });
  await open(page,{views:true,data:fixture,user,userData:{[key]:{version:11,goals:[pins[0]]}}});
  await page.click("#hero .game-link");
  await expect(page.locator("#modal .ach-list")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.click("[aria-controls=cabinet]");
  await expect(path(page).locator(".hunt-rating")).toContainText("2% unlocked it");
  expect(await page.evaluate(()=>window.calls.filter(c=>c.type.endsWith("/save_preferences")))).toEqual([]);
  await noErrors(page);
});

test("a late game response cannot unlock another player's pin",async({page})=>{
  const players=[{entry_id:"one",name:"Pilot"},{entry_id:"two",name:"Partner"}];
  const profile=player=>data(d=>{
    d.recent=[];Object.assign(d.summary,{rarest:[],players,player});
    d.game["steam/900001"].achievements=[pin("a","First light",2,{unlocked:1})];
  });
  const one=profile("one"),two=profile("two");
  await open(page,{views:true,data:one,user,players:{one,two},delay:{game:4000},
    userData:{game_ledger_library_two:{version:11,goals:[pins[0]]}}});
  await page.click("#hero .game-link");
  await page.locator("#players").getByRole("button",{name:"Partner"}).click();
  await expect(page.locator("#players [aria-pressed=true]")).toHaveAttribute("aria-label","Partner");
  await page.clock.runFor(4010);
  await expect(page.locator("#modal")).toBeHidden();
  await page.click("[aria-controls=cabinet]");
  await expect(path(page).locator(".hunt-rating")).toContainText("50% unlocked it");
  await noErrors(page);
});
