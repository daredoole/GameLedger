import { data, expect, noErrors, open, test, keepCoverage } from "./fixtures.mjs";

const go = (page, view) => page.locator(".jumps [aria-controls="+view+"]").click();

test("archive pages through simultaneous awards and searches past 60",async({page})=>{
  const d=data(d=>{
    d.history=Array.from({length:64},(_,i)=>({...d.recent[0],name:"Medal "+i,ach_id:String(i),rarity:i?null:0.2}));
  });
  await open(page,{views:true,data:d});
  await go(page,"cabinet");
  await page.click("#archive summary");
  const more=page.locator("#archive > button");
  await more.click();await more.click();
  await expect(page.locator(".award-row")).toHaveCount(64);
  for(const i of [0,1]){
    const pending=page.waitForEvent("download");
    await page.locator(".award-row .btn").nth(i).click();
    expect((await pending).suggestedFilename()).toBe("gameledger.svg");
  }
  await page.fill("#archive input","medal 63");
  await expect(page.locator(".award-row")).toHaveCount(1);
  await page.click(".award-row .ach");
  await expect(page.locator("#modal")).toBeVisible();
  await page.keyboard.press("Escape");
  await page.click("#archive summary");
  await go(page,"activity");
  await page.click("#timeline summary");
  await page.fill("#timeline input","medal 63");
  await expect(page.locator("#events")).toContainText("Medal 63");
  await page.fill("#timeline input","no such game");
  await expect(page.locator("#events")).toHaveText("None.");
  await page.evaluate(()=>window.__GL__.fail={recent:true});
  await page.fill("#timeline input","medal");
  await expect(page.locator("#older")).toHaveText("Retry");
  await page.evaluate(()=>window.__GL__.fail={});
  await page.click("#older");
  await expect(page.locator(".event")).toHaveCount(30);
  await noErrors(page);
});

test("searches sync by player and can be restored explicitly",async({page})=>{
  const user={id:"test"};
  await open(page,{views:true,user});
  await go(page,"collection");
  await page.fill("#q","Velocity");
  await page.click("#library-tools");
  await page.getByText("Compact covers").click();
  await page.fill("#studio .search","Racing");
  await page.getByText("Save filters").click();
  const pending=page.waitForEvent("download");
  await page.getByText("Download settings").click();
  const file=await (await pending).path();
  await page.getByText("Remove",{exact:true}).click();
  const picker=page.locator("#studio [type=file]");
  await picker.setInputFiles({name:"bad.json",mimeType:"application/json",buffer:Buffer.from("{}")});
  await expect(page.locator("#studio")).toContainText("Invalid settings");
  await picker.setInputFiles(file);
  await page.getByText("Replace settings",{exact:true}).click();
  await expect(page.locator("#library")).toHaveClass(/compact/);
  await page.fill("#q","");
  const userData=await page.evaluate(()=>structuredClone(window.userData));
  await open(page,{views:true,user,userData});
  await go(page,"collection");
  await page.click("#library-tools");
  await page.locator("#studio").getByText("Racing",{exact:true}).click();
  await expect(page.locator("#q")).toHaveValue("Velocity");
  await page.click("#library-tools");
  await page.getByText("Pick a random game").click();
  await expect(page.locator("#modal")).toBeVisible();
  await noErrors(page);
});

test("board supports dragging and selecting a status with retry on failure",async({page})=>{
  await open(page,{views:true,user:{id:"test"},fail:{save_preferences:true,get_user_data:true},data:data(d=>{
    for(let i=0;i<30;i++)d.games.push({...d.games[0],name:"Extra "+i,id:"e"+i,status:null});
  })});
  await go(page,"collection");
  await page.evaluate(()=>window.__GL__.fail={});
  await page.click("#cloud-warning");
  await expect(page.locator("#cloud-warning")).toBeHidden();
  await page.click("#board");
  const lane=page.locator("[data-lane=backlog]");
  await lane.getByText("Show more").click();
  const article=lane.locator("article").first();
  const title=await article.locator("b").innerText();
  await article.dragTo(page.locator("[data-lane=playing] h3"));
  await expect(page.locator("[data-lane=playing]")).toContainText(title);
  await page.evaluate(()=>window.__GL__.fail={set_notes:true});
  await article.locator("select").selectOption("completed");
  await expect(page.locator("#studio")).toContainText("Could not save");
  await page.click("#studio header button");
  await noErrors(page);
});

test("weekly chart supports touch, keyboard, filters and reversible Home ordering",async({page})=>{
  await open(page,{views:true,data:data(d=>{
    d.games[1].last_played=d.generated_at-65*86400;
    d.games[1].ach_total=10;d.games[1].ach_unlocked=9;
    d.summary.live=[];
  })});
  await page.click("#edit-home");
  const check=page.locator("#studio input").first();
  await check.uncheck();await expect(page.locator("#week")).toBeHidden();
  await check.check();
  await page.locator('#studio [aria-label^="Move down"]').first().click();
  await page.locator('#studio [aria-label^="Move up"]').nth(1).click();
  await page.keyboard.press("Escape");
  await page.locator(".suggest").first().click();
  await page.keyboard.press("Escape");
  const bars=page.locator("#week button");
  await bars.first().focus();await expect(page.locator("#tip")).toBeVisible();
  await bars.first().click();
  await expect(page.locator("#activity")).toBeVisible();
  await expect(page.locator("#daily svg").first()).toBeAttached();
  await page.locator("#daily").evaluate(el=>{
    const frame=el.closest(".plot-frame");
    for(const [type,points] of [["touchstart",[30,80]],["touchmove",[31,81]],["touchmove",[30,130]],["touchmove",[30,80]],["touchstart",[30]],["touchmove",[30]]]){
      const e=new Event(type,{bubbles:true,cancelable:true});
      e.touches=points.map(clientX=>({clientX}));
      frame.dispatchEvent(e);
    }
  });
  await go(page,"collection");
  await page.locator("#library>button").first().click();
  const swipe=async(x,y)=>page.locator("#modal .m-hero").evaluate((el,[x,y])=>{
    for(const type of ["touchstart","touchend"]){
      const e=new Event(type,{bubbles:true});e.touches=[{clientX:160,clientY:30}];e.changedTouches=[{clientX:x,clientY:y}];el.dispatchEvent(e);
    }
  },[x,y]);
  await swipe(80,200);await swipe(60,30);
  await expect(page.locator(".step-prev")).toBeEnabled();
  await swipe(260,30);await expect(page.locator(".step-prev")).toBeDisabled();
  await noErrors(page);
});

test("a ten thousand game library renders in batches and restores the browsing position",async({page})=>{
  await open(page,{views:true,data:data(d=>{
    for(let i=d.games.length;i<10000;i++)d.games.push({...d.games[0],id:"load"+i,name:"Title "+i});
  })});
  await go(page,"collection");
  await expect(page.locator("#lib-count")).toContainText("10000");
  expect(await page.locator("#library > button").count()).toBeLessThan(200);
  await page.evaluate(()=>window.scrollTo(0,1250));
  await go(page,"hero");
  await go(page,"collection");
  expect(await page.evaluate(()=>window.scrollY)).toBeGreaterThan(900);
  await page.fill("#q","Title 9999");
  await expect(page.locator("#library > button")).toHaveCount(1);
  await noErrors(page);
});

test("journal, artwork, review, related games and official store media",async({page})=>{
  const d=data(d=>{
    d.games[0].genres=["Strategy"];d.games[2].genres=["Strategy"];
    Object.assign(d.details["steam/900001"].details,{dlc:[123],trailers:["https://video.steamstatic.com/test.mp4","https://bad.test/test.mp4"]});
  });
  await open(page,{views:true,data:d});
  const game=()=>page.click("#hero .game-link");
  await game();
  await expect(page.getByText("Official trailer ↗")).toHaveCount(1);
  await page.getByText(/Downloadable content/).click();
  await expect(page.locator(".m-body a[href*='/app/123/']")).toBeVisible();
  await page.getByText("Playtime ranking").click();
  await expect(page.locator(".companions ol")).toContainText("Nova");
  await page.click(".journal summary");
  await page.fill(".journal textarea:first-of-type","<b>No markup</b>");
  await page.getByText("Add entry").click();
  await page.fill(".journal [aria-label='My review']","Loved the soundtrack.");
  await page.click(".journal input[type=date]");
  const file=page.locator(".journal [type=file]");
  await file.setInputFiles({name:"bad.gif",mimeType:"image/gif",buffer:Buffer.from("no")});
  await expect(page.locator(".journal [role=status]")).toContainText("PNG");
  await file.setInputFiles({name:"good.png",mimeType:"image/png",buffer:Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==","base64")});
  await expect(page.locator(".m-head img").first()).toHaveAttribute("src",/^data:image/);
  await page.keyboard.press("Escape");
  await keepCoverage(page);
  await page.reload();
  await game();await page.click(".journal summary");
  await expect(page.locator(".entries p")).toHaveText("<b>No markup</b>");
  await expect(page.locator(".journal [aria-label='My review']")).toHaveValue("Loved the soundtrack.");
  await page.getByText("Reset cover").click();
  await page.fill(".journal textarea:first-of-type","Second");await page.getByText("Add entry").click();await page.locator(".entries button").first().click();
  await page.locator(".companions button").first().click();
  await expect(page.locator(".game-title h2")).toHaveText("Velocity Circuit");
  await noErrors(page);
});

test("manual edition groups retain the original copies and searchable aliases",async({page})=>{
  await open(page,{views:true,user:{id:"demo"}});
  await go(page,"collection");
  for(const title of ["Velocity Circuit","Starfall Tactics"]){
    await page.fill("#q",title);await page.locator("#library > button").first().click();
    await page.click(".journal summary");
    await page.fill(".journal [aria-label='Edition group']","My pair");
    await page.locator(".journal").getByText("Apply").click();
  }
  await expect(page.locator("#library>button")).toHaveCount(1);
  await page.locator("#library > button").click();
  await expect(page.locator(".m-head .badge")).toHaveCount(2);
  await noErrors(page);
});

test("monthly stories, household summaries, goals and matching year to date",async({page})=>{
  const mine=data(d=>{
    Object.assign(d.summary,{player:"one",players:[{entry_id:"one",name:"One"},{entry_id:"two",name:"Two"},{entry_id:"lost",name:"Offline"}]});
    for(const game of d.games.slice(0,2))Object.assign(game,{status:"backlog",first_seen:d.generated_at-4400,price:12.5,release_date:"2026-12-02"});
    d.daily["9200"].push({day:"2025-01-01",platform:"steam",minutes:100,name:"Unmatched",id:"lost"});
  });
  await open(page,{views:true,data:mine,players:{one:mine,two:data(d=>d.summary.live=[])}});
  await go(page,"activity");
  await page.click("#household");
  await expect(page.locator("#studio")).toContainText("Unavailable");
  await page.keyboard.press("Escape");
  await page.click("#story");
  await expect(page.locator(".story")).toContainText("Released");
  await page.getByRole("button",{name:"Previous month"}).click();await page.getByRole("button",{name:"Next month"}).click();
  await page.fill("#studio .search","Complete Chapter 3");
  await page.getByText("Add goal").click();
  await expect(page.locator(".story")).toContainText("Complete Chapter 3");
  await page.locator("#studio").getByText("Remove").click();
  await page.locator(".story article button").first().click();
  await page.click("#year-to-date");
  await expect(page.locator(".story")).toContainText("Priced games only");
  await expect(page.locator(".story")).toContainText("Oldest backlog");
  await page.keyboard.press("Escape");
  await page.evaluate(()=>window.__GL__.fail={daily:true});await page.click("#year-to-date");
  await page.evaluate(()=>window.__GL__.fail={});await page.getByText("Retry",{exact:true}).click();
  await expect(page.locator(".story")).toContainText("Days played");
  await page.keyboard.press("Escape");
  await page.click("#sync");
  await page.locator("#studio").getByText("Sync now").click();
  await noErrors(page);
});

test("monthly challenge, optional levels and a newly earned achievement",async({page})=>{
  await open(page,{views:true});
  await go(page,"cabinet");
  await page.selectOption(".quest select","25");
  await page.check(".quest input");
  await expect(page.locator(".quest progress")).toHaveAttribute("max","25");
  await page.evaluate(()=>{const d=window.__GL__.data;d.recent.unshift({...d.recent[0],name:"First win",unlocked_at:d.generated_at});});
  await page.click("#refresh");
  await page.clock.runFor(12000);
  await expect(page.locator("#celebrate")).toContainText("First win");
  await page.clock.runFor(5001);
  await expect(page.locator("#celebrate")).toBeHidden();
  await noErrors(page);
});

test("TV controls work with arrows, D-pad and controller buttons only while enabled",async({page})=>{
  await open(page,{views:true});
  await page.evaluate(()=>{
    window.pad=null;
    Object.defineProperty(navigator,"getGamepads",{configurable:true,value:()=>[window.pad]});
  });
  await page.click("#television");
  await expect(page.locator("#hero .game-link")).toBeFocused();
  await page.keyboard.press("ArrowRight");await page.keyboard.press("ArrowLeft");
  const button=async n=>{
    await page.evaluate(i=>{window.pad={buttons:{[i]:{pressed:true}},axes:[]};},n);
    await page.clock.runFor(250);
    await page.evaluate(()=>window.pad=null);await page.clock.runFor(110);
  };
  await button(15);await button(14);await button(0);
  await expect(page.locator("#modal")).toBeVisible();
  await button(13);await button(12);await button(1);
  await expect(page.locator("#modal")).toBeHidden();
  await page.keyboard.press("Escape");
  await expect(page.locator("#television")).toHaveAttribute("aria-pressed","false");
  await page.evaluate(()=>Object.defineProperty(navigator,"getGamepads",{value:()=>{throw Error();}}));
  await page.click("#television");await page.clock.runFor(150);
  await page.click("#television");await noErrors(page);
});

test("TV mode uses the active stick, ignores drift and repeats only movement",async({page})=>{
  await open(page,{views:true});
  await page.clock.pauseAt(await page.evaluate(()=>Date.now()+1000));
  await page.evaluate(()=>{
    const idle={buttons:[],axes:[0.1,-0.05]};
    window.pad={buttons:[],axes:[-0.35,0.42]};
    Object.defineProperty(navigator,"getGamepads",{value:()=>[null,{buttons:[],axes:[]},idle,window.pad]});
  });
  const move=async(x,y,ms=100,button=null)=>{
    await page.evaluate(([x,y,i])=>{
      window.pad={axes:[x,y],buttons:i===null?[]:{[i]:{pressed:true}}};
    },[x,y,button]);
    await page.clock.runFor(ms);
  };
  await page.click("#television");
  const hero=page.locator("#hero .game-link");
  await page.clock.runFor(700);
  await expect(hero).toBeFocused();
  await move(0.8,0.3);
  await expect(hero).not.toBeFocused();
  await page.clock.runFor(400);
  await move(-1,0);
  await expect(hero).toBeFocused();
  await page.evaluate(()=>{
    window.steps=0;
    document.addEventListener("focusin",()=>window.steps++);
  });
  await move(0.2,1,800);
  expect(await page.evaluate(()=>window.steps)).toBe(3);
  await move(0,-1,800);
  await expect(hero).toBeFocused();
  await move(0,-1,100,15);
  await move(-1,0);
  await expect(hero).toBeFocused();
  await move(0,0,1100,0);
  await expect(page.locator("#modal")).toBeVisible();
  await move(0,0);
  await move(0,0,1100,1);
  await expect(page.locator("#modal")).toBeHidden();
  await expect(page.locator("#television")).toHaveAttribute("aria-pressed","true");
  await move(0,0);
  await page.keyboard.press("Escape");
  await noErrors(page);
});

test("TV mode waits for release when focus leaves and returns between polls",async({page})=>{
  await open(page,{views:true});
  await page.clock.pauseAt(await page.evaluate(()=>Date.now()+1000));
  await page.evaluate(()=>{
    window.pad={buttons:[],axes:[0,0]};
    Object.defineProperty(navigator,"getGamepads",{value:()=>[window.pad]});
  });
  await page.click("#television");
  const hero=page.locator("#hero .game-link");
  await expect(hero).toBeFocused();
  const press=async i=>{
    await page.evaluate(n=>{window.pad.buttons=n===null?[]:{[n]:{pressed:true}};},i);
    await page.clock.runFor(250);
  };
  await page.evaluate(()=>{
    // Background tabs can suspend the interval until the window regains focus.
    window.dispatchEvent(new Event("blur"));
    window.pad.buttons=[{pressed:true}];
    window.dispatchEvent(new Event("focus"));
  });
  await page.clock.runFor(700);
  await expect(page.locator("#modal")).toBeHidden();
  await press(null);
  await press(0);
  await expect(page.locator("#modal")).toBeVisible();
  await press(null);
  await page.evaluate(()=>document.dispatchEvent(new Event("visibilitychange")));
  await press(1);
  await expect(page.locator("#modal")).toBeVisible();
  await press(null);
  await press(1);
  await expect(page.locator("#modal")).toBeHidden();
  await page.keyboard.press("Escape");
  await noErrors(page);
});

test("TV mode discards background input and stays inside a dialog",async({page})=>{
  await open(page,{views:true});
  await page.evaluate(()=>{
    window.pad={buttons:{0:{pressed:true}},axes:[]};
    Object.defineProperty(navigator,"getGamepads",{value:()=>[window.pad]});
    Object.defineProperty(document,"hidden",{configurable:true,value:true});
  });
  await page.click("#television");
  await page.clock.runFor(250);
  await page.evaluate(()=>delete document.hidden);
  await page.clock.runFor(250);
  await expect(page.locator("#modal")).toBeHidden();
  await page.evaluate(()=>{
    window.pad=null;
    const dialog=document.createElement("dialog");
    dialog.id="loading";
    dialog.textContent="Loading";
    document.body.append(dialog);
    dialog.showModal();
  });
  await page.clock.runFor(150);
  await page.keyboard.press("ArrowDown");
  await page.evaluate(()=>{window.pad={buttons:{0:{pressed:true}},axes:[]};});
  await page.clock.runFor(150);
  await expect(page.locator("#loading")).toBeVisible();
  await page.evaluate(()=>{
    const dialog=document.querySelector("#loading");
    dialog.append(document.createElement("button"),document.createElement("button"));
  });
  await page.keyboard.press("ArrowUp");
  await expect(page.locator("#loading button").last()).toBeFocused();
  await page.evaluate(()=>document.activeElement.blur());
  await page.keyboard.press("ArrowDown");
  await expect(page.locator("#loading button").first()).toBeFocused();
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await noErrors(page);
});

test("settings migrate from Home Assistant, filters use the active shelf, archive ignores stale responses",async({page})=>{
  const record={group:123,review:0,art:"bad",entries:false};
  const remote={version:99,show:"all",plans:[{day:"2026-12-22",text:"Test"}],records:{"/game/steam/900001":record},lists:[["star",["starfall tactics"]]],current:"star"};
  await open(page,{views:true,user:{id:"me"},userData:{game_ledger_library_default:remote}});
  await go(page,"collection");
  await expect(page.locator("#show")).toHaveValue("all");
  await expect(page.locator("#shelves")).toHaveValue("star");
  await page.click("#library-tools");
  for(const n of ["Fav","Fav"]){
    await page.fill("#studio .search",n);await page.getByText("Save filters").click();
  }
  await page.locator("#studio [type=file]").setInputFiles({name:"large.json",mimeType:"application/json",buffer:Buffer.alloc(4200000)});
  await expect(page.locator("#studio")).toContainText("Invalid settings");
  await page.locator(".saved-list button").first().click();
  await page.locator("#library > button").first().click();
  await page.click(".journal summary");await page.fill(".journal [aria-label='Edition group']","Chosen");await page.locator(".journal").getByText("Apply").click();
  await expect(page.locator("#library>button")).toHaveCount(1);
  await go(page,"activity");
  await page.click("#story");await page.getByRole("button",{name:"Next month"}).click();await page.keyboard.press("Escape");
  await page.selectOption("#platform-choice","steam");
  await page.evaluate(()=>window.__GL__.delay={recent:400});
  await page.click("#timeline summary");await page.fill("#timeline input","no such game");
  await expect(page.locator("#events")).toHaveText("None.");
  await noErrors(page);
});

test("a year with no dated play and navigating away mid-request",async({page})=>{
  await open(page,{views:true,data:data(d=>{d.daily["9200"]=[];})});
  await go(page,"activity");await page.click("#year-to-date");
  await expect(page.locator(".story")).toContainText("Days played");
  await page.keyboard.press("Escape");
  // Keep the response pending even when a loaded runner takes a second to switch dialogs.
  await page.evaluate(()=>window.__GL__.delay={daily:10000});
  await page.click("#year-to-date");
  await expect(page.locator("#studio .story")).toHaveText("Loading");
  await page.keyboard.press("Escape");
  await page.click("#story");
  await page.clock.fastForward(11000);
  await expect(page.locator(".story")).toContainText("Tracked");
  await noErrors(page);
});

test("a quiet prior year, cached failed images and a newer remote layout",async({page})=>{
  const d=data(d=>{
    d.daily["9200"]=d.daily["371"].filter(r=>r.day.startsWith("2026-"));
    d.games[0].cover=["http://img.test/bad-1.png"];
    d.games[1].last_played=d.games[2].last_played=d.generated_at-90*86400;
    d.games[0].ach_total=10;d.games[0].ach_unlocked=9;
    d.games[1].ach_total=10;d.games[1].ach_unlocked=8;
  });
  await open(page,{views:true,user:{id:"new"},data:d});
  await go(page,"collection");
  await expect(page.locator("#library .fallback").first()).toBeVisible();
  await page.fill("#q","Velocity");
  await expect(page.locator("#library .fallback")).toHaveCount(1);
  await go(page,"activity");await page.click("#year-to-date");
  await expect(page.locator(".story")).toContainText("—");
  await page.keyboard.press("Escape");
  await page.evaluate(()=>{window.userData.game_ledger_library_default={version:Date.now()+100000,compact:true};});
  await page.clock.runFor(300001);
  await expect(page.locator("#library")).toHaveClass(/compact/);
  await noErrors(page);
});

test("launch is independent, foreign drags and a late cover upload leave games alone",async({page})=>{
  await open(page,{views:true,data:data(d=>{d.summary.live=[];})});
  await page.locator("#hero a").first().evaluate(a=>a.addEventListener("click",e=>e.preventDefault()));
  await page.locator("#hero a").first().click();
  await expect(page.locator("#modal")).toBeHidden();
  await go(page,"collection");await page.click("#board");
  await page.locator("[data-lane=playing]").dispatchEvent("drop");
  await page.keyboard.press("Escape");
  await page.locator("#library>button").first().click();
  await page.click(".journal summary");
  await page.evaluate(()=>{
    const bitmap=window.createImageBitmap;
    window.createImageBitmap=file=>new Promise(resolve=>{window.finishBitmap=()=>resolve(bitmap(file));});
  });
  await page.locator(".journal [type=file]").setInputFiles({name:"good.png",mimeType:"image/png",buffer:Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==","base64")});
  await page.click("#modal .step-next");await expect(page.locator("#modal .step-prev")).toBeEnabled();
  await page.evaluate(()=>window.finishBitmap());
  await expect(page.locator("#modal .m-head img")).toHaveCount(0);
  await noErrors(page);
});

test("monthly goal without any tracked play",async({page})=>{
  await open(page,{views:true,data:data(d=>{d.daily["371"]=[];d.sessions["371"]=[];})});
  await go(page,"activity");await page.click("#story");
  await page.fill("#studio .search","Start a new game");await page.getByText("Add goal").click();
  await expect(page.locator(".story")).toContainText("Start a new game");
  await noErrors(page);
});

test("a failed settings read never replaces another device's collections with defaults",async({page})=>{
  const key="game_ledger_library_default";
  const remote={version:123,lists:[["@Favorites",["starfall tactics"]]],current:"@Favorites",show:"all"};
  await open(page,{views:true,user:{id:"new-device"},userData:{[key]:remote},fail:{get_user_data:true}});
  await go(page,"collection");
  await expect(page.locator("#cloud-warning")).toBeVisible();
  expect(await page.evaluate(k=>window.userData[k],key)).toEqual(remote);
  await page.evaluate(()=>window.__GL__.fail={});
  await page.click("#cloud-warning");
  await expect(page.locator("#shelves")).toHaveValue("@Favorites");
  await expect(page.locator("#library>button")).toHaveCount(1);
  expect(await page.evaluate(()=>window.calls.filter(m=>m.type==="game_ledger/save_preferences"))).toHaveLength(0);
  await noErrors(page);
});

test("failed library writes retry from the local copy after reading the account",async({page})=>{
  await open(page,{views:true,user:{id:"retry"},fail:{save_preferences:true}});
  await go(page,"collection");await page.fill("#q","Velocity");
  await expect(page.locator("#cloud-warning")).toBeVisible();
  await page.evaluate(()=>window.__GL__.fail={});
  await page.click("#cloud-warning");
  await expect.poll(()=>page.evaluate(()=>window.userData.game_ledger_library_default?.q)).toBe("Velocity");
  await noErrors(page);
});

test("a goal follows the selected month across New Year and submits from the keyboard",async({page})=>{
  await page.emulateMedia({reducedMotion:"reduce"});
  await page.setViewportSize({width:390,height:844});
  await open(page,{views:true,now:Date.parse("2026-12-31T12:00:00-05:00")});
  await go(page,"activity");await page.click("#story");
  const date=page.locator(".goal-form [type=date]"),goal=page.locator(".goal-form .search");
  const next=page.getByRole("button",{name:"Next month"});
  const start=(await next.boundingBox()).y;
  await expect(date).toHaveValue("2026-12-31");
  await goal.fill("Finish the campaign");
  await date.fill("");
  await expect(page.getByRole("button",{name:"Add goal"})).toBeDisabled();
  await next.click();
  await expect(date).toHaveValue("2027-01-01");
  expect((await next.boundingBox()).y).toBeCloseTo(start,0);
  await goal.press("Enter");
  await expect(page.locator(".monthly article")).toContainText("Finish the campaign");
  await expect(goal).toBeFocused();
  await page.getByRole("button",{name:"Previous month"}).click();
  await expect(date).toHaveValue("2026-12-31");
  await expect(page.locator(".monthly")).not.toContainText("Finish the campaign");
  await next.click();await next.click();
  await expect(date).toHaveValue("2027-02-01");
  for(const width of [320,360,768]){
    await page.setViewportSize({width,height:844});
    expect(await page.locator(".studio-scroll").evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
  }
  await noErrors(page);
});

test("a queued game dialog close cannot dismiss a newly focused weekly bar",async({page})=>{
  await open(page,{views:true});
  await page.locator(".suggest").first().click();
  await expect(page.locator("#modal")).toBeVisible();
  // Close queues an event. Move focus before the browser delivers it.
  await page.locator("#modal").evaluate(dialog=>new Promise(resolve=>{
    dialog.addEventListener("close",()=>resolve(),{once:true});
    dialog.close();
    document.querySelector("#week button").focus();
  }));
  await expect(page.locator("#week button").first()).toBeFocused();
  await expect(page.locator("#tip")).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(page.locator("#week button").nth(1)).toBeFocused();
  await expect(page.locator("#tip")).toBeVisible();
  await noErrors(page);
});

test("monthly goal progress survives sync and can be undone with the keyboard",async({page})=>{
  const user={id:"reader"},key="game_ledger_library_default";
  const plans=[
    {day:"2026-12-03",text:"Visit the lighthouse"},
    {day:"2026-12-03",text:"Collect <five> stars",done:true},
    {day:"2027-01-01",text:"New season",done:true},
  ];
  await page.setViewportSize({width:320,height:700});
  await open(page,{views:true,user,userData:{[key]:{version:22,plans}}});
  const story=async()=>{
    await go(page,"activity");await page.click("#story");
  };
  await story();
  const check=page.getByRole("checkbox",{name:plans[0].text});
  const summary=page.locator(".month-progress");
  await expect(summary).toContainText("1 of 2");
  await expect(check).not.toBeChecked();
  await check.focus();await page.keyboard.press("Space");
  await expect(check).toBeFocused();
  await expect(summary).toContainText("2 of 2");
  await expect(summary.locator("progress")).toHaveJSProperty("value",2);
  await expect.poll(()=>page.evaluate(k=>window.userData[k].plans[0].done,key)).toBe(true);
  const userData=await page.evaluate(()=>structuredClone(window.userData));
  await page.evaluate(()=>localStorage.clear());
  await open(page,{views:true,user,userData});
  await story();
  await expect(check).toBeChecked();
  await check.uncheck();
  await expect(summary).toContainText("1 of 2");
  await page.getByRole("button",{name:"Remove goal · Collect <five> stars"}).click();
  await expect(summary).toContainText("0 of 1");
  await expect(page.locator(".goal-form .search")).toBeFocused();
  await page.getByRole("button",{name:"Remove goal · Visit the lighthouse"}).click();
  await expect(summary).toHaveCount(0);
  await page.getByRole("button",{name:"Next month"}).click();
  await expect(summary).toContainText("1 of 1");
  expect(await page.locator(".studio-scroll").evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
  await noErrors(page);
});
test("TV mode ignores Confirm or Back already held when enabled",async({page})=>{
  await open(page,{views:true});
  await page.clock.pauseAt(await page.evaluate(()=>Date.now()+1000));
  await page.evaluate(()=>{
    window.pad={buttons:[{pressed:true}],axes:[]};
    Object.defineProperty(navigator,"getGamepads",{value:()=>[window.pad]});
  });
  const tv=page.locator("#television");
  const modal=page.locator("#modal");
  const press=async i=>{
    await page.evaluate(n=>{window.pad.buttons=n===null?[]:{[n]:{pressed:true}};},i);
    await page.clock.runFor(300);
  };
  await tv.click();
  await page.clock.runFor(800);
  await expect(modal).toBeHidden();
  await press(null);
  await press(0);
  await expect(modal).toBeVisible();
  await press(null);
  await press(1);
  await expect(modal).toBeHidden();
  await tv.click();
  await tv.click();
  await page.clock.runFor(800);
  await expect(tv).toHaveAttribute("aria-pressed","true");
  await press(null);
  await press(1);
  await expect(tv).toHaveAttribute("aria-pressed","false");
  await noErrors(page);
});

test("TV waits for neutral input when connecting or losing a controller",async({page})=>{
  await open(page,{views:true});
  await page.clock.pauseAt(await page.evaluate(()=>Date.now()+1000));
  await page.evaluate(()=>{
    window.pads=[{buttons:[],axes:[]},null];
    Object.defineProperty(navigator,"getGamepads",{value:()=>window.pads});
  });
  await page.click("#television");
  const modal=page.locator("#modal");
  const change=async(button,event)=>{
    await page.evaluate(([button,event])=>{
      window.pads[1]={buttons:button===null?[]:{[button]:{pressed:true}},axes:[0,0]};
      if(event==="gamepaddisconnected")window.pads[0]=null;
      if(event)window.dispatchEvent(new Event(event));
    },[button,event]);
    await page.clock.runFor(650);
  };
  await change(0,"gamepadconnected");
  await expect(modal).toBeHidden({timeout:1200});
  await change(null);
  await change(0);
  await expect(modal).toBeVisible();
  await change(null);
  await change(1,"gamepaddisconnected");
  await expect(modal).toBeVisible();
  await change(null);
  await change(1);
  await expect(modal).toBeHidden();
  await page.keyboard.press("Escape");
  await noErrors(page);
});
