import AxeBuilder from "@axe-core/playwright";
import { data, expect, noErrors, open, test, tvController } from "./fixtures.mjs";
import { serve } from "./site-server.mjs";

const title="Tides & Stars 🪐 <arcade>";
const report=()=>data(d=>{
  d.wrapped={2026:{
    year:2026, minutes:6134, days_played:82, achievements:217, new_games:10, genres:[],
    top_games:[{name:title, minutes:5000, game_id:"private-id", platform:"steam"}],
    months:[6134,...Array(11).fill(0)], notes:"private notes",
  }};
  d.timeline=[];
  d.daily[371]=d.daily[9200]=[47,31,900].map((minutes,i)=>({
    day:"2026-12-0"+(i+1),platform:"steam",id:"900001",name:title,minutes,est:i===2,
  }));
});
const button=(p,name)=>p.getByRole("button",{name,exact:true});
const panel=p=>p.locator(".wr-send-dialog");
async function annual(page) {
  await open(page,{data:report()});
  await page.click("#wrapped-open");
  await button(page,"Send Wrapped").click();
}
async function stub(page){
  await page.addInitScript(()=>{
    window.links=[];
    Object.defineProperty(navigator,"clipboard",{value:{writeText:async link=>window.links.push(link)}});
    navigator.canShare=()=>true;
    navigator.share=async ({files:[file]})=>{
      window.sent=[file.name,file.type,file.size];
    };
  });
}
async function copy(page){
  await button(page,"Copy link").click();
  await expect(panel(page)).toContainText("Link copied");
  return page.evaluate(()=>window.links.at(-1));
}
const fields=link=>JSON.parse(decodeURIComponent(new URL(link).hash.slice(4)));

test("the link is a portable snapshot and the receiver sees exactly the preview",async({page,context})=>{
  await stub(page);
  await page.setViewportSize({width:390,height:844});
  await annual(page);
  const box=panel(page);
  const opt=box.getByRole("checkbox");
  await expect(opt).not.toBeChecked();
  const link=await copy(page);
  expect(link).toMatch(/^https:\/\/daredoole\.github\.io\/GameLedger\/wrapped\/#v1=/);
  expect(fields(link)).toEqual(["2026",6134,82,217,"","en"]);
  const save=box.getByRole("link",{name:"Save image"});
  const initial=await save.getAttribute("href");
  await opt.check();
  await expect(box).not.toContainText("Link copied");
  const named=await copy(page);
  expect(fields(named)).toEqual(["2026",6134,82,217,title,"en"]);
  expect(await save.getAttribute("href")).not.toEqual(initial);
  await button(page,"Share image").click();
  await expect.poll(()=>page.evaluate(()=>window.sent)).toEqual(["gameledger-wrapped-2026.png","image/png",expect.any(Number)]);
  const guest=await context.newPage();
  const {missing,errors}=await serve(guest);
  for(const address of [named,link]){
    await guest.goto("http://site.test/wrapped/"+new URL(address).hash);
    if(address===link)await opt.uncheck();
    await expect(guest.getByRole("img")).toHaveAccessibleName(await box.locator("canvas").getAttribute("aria-label"));
    // Firefox includes a per-encode ancillary chunk. Compare decoded pixels.
    const credit=guest.getByRole("link",{name:"Made with GameLedger · GitHub"});
    await expect(credit).toHaveAttribute("href","https://github.com/daredoole/GameLedger");
    await expect(credit).toHaveAttribute("rel","noopener noreferrer");
    await expect(credit).toHaveAttribute("target","_blank");
    const received=await guest.getByRole("link",{name:"Save image"}).getAttribute("href");
    const identical=await save.evaluate(async (a,other)=>{
      async function decode(src){
        const img=new Image();
        img.src=src;
        await img.decode();
        const c=document.createElement("canvas");
        c.width=img.naturalWidth;c.height=img.naturalHeight;
        const x=c.getContext("2d");
        x.drawImage(img,0,0);
        return x.getImageData(0,0,c.width,c.height).data;
      }
      const [before,after]=await Promise.all([decode(a.href),decode(other)]);
      return before.length===1080*1350*4&&before.length===after.length&&before.every((v,i)=>v===after[i]);
    },received);
    expect(identical).toBe(true);
  }
  expect({missing,errors}).toEqual({missing:[],errors:[]});
  // Check the browser actually opens the repo without sending a referrer.
  const repo="https://github.com/daredoole/GameLedger";
  await context.route("https://github.com/**",route=>route.fulfill({body:"GameLedger",contentType:"text/plain"}));
  const [tab,request]=await Promise.all([
    guest.waitForEvent("popup"),context.waitForEvent("request",r=>r.url()===repo),
    guest.locator(".wr-credit").click()
  ]);
  expect(request.headers().referer).toBeUndefined();
  expect(await tab.evaluate(()=>window.opener===null)).toBe(true);
  await tab.close();
  await guest.close();
  const {violations}=await new AxeBuilder({page}).include(".wr-send-dialog").withTags(["wcag2a","wcag2aa","wcag21aa"]).analyze();
  expect(violations.map(v=>v.id)).toEqual([]);
  await button(page,"Close").click();
  await expect(button(page,"Send Wrapped")).toBeFocused();
  await noErrors(page);
});

test("the credit stays above the controls on short screens with all sharing actions",async({page})=>{
  await stub(page);
  await page.setViewportSize({width:320,height:568});
  await open(page,{data:report(),language:"fr"});
  await page.click("#wrapped-open");
  await page.keyboard.press("End");
  await expect(page.locator(".wr-actions button:visible")).toHaveCount(2);
  for(const [width,height] of [[320,568],[550,360],[400,800]]){
    await page.setViewportSize({width,height});
    await page.keyboard.press("End");
    const credit=page.locator(".wr-slide .wr-credit");
    await expect(credit).toBeInViewport({ratio:1});
    expect(await credit.evaluate(el=>el.getBoundingClientRect().bottom<=
      el.closest(".wr-slides").getBoundingClientRect().bottom)).toBe(true);
  }
  await noErrors(page);
});

test("monthly recap excludes estimates and uses the selected month even with recording disabled",async({page})=>{
  await page.setViewportSize({width:320,height:568});
  await page.addInitScript(()=>{window.MediaRecorder=undefined;});
  await stub(page);
  await open(page,{data:report(),views:true});
  await page.click("[aria-controls=activity]");
  await page.click("#story");
  await page.click(".month-watch");
  await button(page,"Play slideshow").click();
  await button(page,"Send Wrapped").click();
  await expect(page.locator(".wr-play")).toHaveAccessibleName("Play slideshow");
  const box=panel(page);
  await expect(box.locator("canvas")).toHaveAccessibleName(/December 2026.*1h 18m.*Days played · 2/);
  expect(fields(await copy(page))).toEqual(["2026-12",78,2,0,"","en"]);
  await expect(box.locator("a[download]")).toHaveAttribute("download","gameledger-wrapped-2026-12.png");
  for(const selector of [".wr-send-dialog",".wr-bar"])expect(await page.locator(selector).evaluate(el=>el.scrollWidth-el.clientWidth)).toBe(0);
  await page.keyboard.press("Escape");
  await expect(button(page,"Send Wrapped")).toBeFocused();
  await noErrors(page);
});

test("a blocked clipboard keeps manual copy available and a cancelled share stays quiet",async({page})=>{
  await page.addInitScript(()=>{
    Object.defineProperty(navigator,"clipboard",{value:undefined});
    navigator.canShare=()=>true;
    navigator.share=async()=>{throw new DOMException("dismissed","AbortError");};
  });
  await annual(page);
  await button(page,"Share image").click();
  await expect(panel(page)).not.toContainText("Could not share");
  await button(page,"Copy link").click();
  const field=panel(page).getByRole("textbox");
  await expect(field).toBeVisible();
  expect(fields(await field.inputValue())).toEqual(["2026",6134,82,217,"","en"]);
  await panel(page).getByRole("checkbox").check();
  await expect(field).toBeHidden();
  await expect(panel(page).locator("input[type=text]")).toHaveValue("");
  await noErrors(page);
});

test("TV navigation reaches the title switch even when file sharing is blocked",async({page})=>{
  await page.addInitScript(()=>{
    navigator.share=async()=>{};
    navigator.canShare=({files:[file],title})=>{
      if(title==="GameLedger Wrapped")window.probedType=file.type;
      throw new Error("not supported");
    };
  });
  await open(page,{data:report()});
  const press=await tvController(page);
  await page.click("#television");
  await page.click("#wrapped-open");
  await button(page,"Send Wrapped").click();
  await press(13);
  await press(0);
  await expect(panel(page).getByRole("checkbox")).toBeChecked();
  await page.keyboard.press("ArrowDown");
  await expect(button(page,"Copy link")).toBeFocused();
  // The action starts hidden while the canvas encodes. Wait for the real
  // support check before asserting that its exception leaves sharing off.
  await expect.poll(()=>page.evaluate(()=>window.probedType)).toBe("image/png");
  await expect(button(page,"Share image")).toHaveCount(0);
  await expect(panel(page).locator("a[download]")).toHaveAttribute("download",/\.png$/);
  await noErrors(page);
});

test("stale clipboard promises cannot reveal an earlier version of the card",async({page})=>{
  await page.addInitScript(()=>{
    Object.defineProperty(navigator,"clipboard",{value:{writeText:()=>new Promise((resolve,reject)=>{
      window.finish=resolve;window.fail=reject;
    })}});
  });
  await annual(page);
  for(const result of ["finish","fail"]){
    await button(page,"Copy link").click();
    await panel(page).getByRole("checkbox").click();
    await page.evaluate(key=>window[key](),result);
    await expect(panel(page).getByRole("textbox")).toHaveCount(0);
    await expect(panel(page)).not.toContainText("Link copied");
  }
  await noErrors(page);
});

test("short totals, translated labels, long game titles and rejected file sharing",async({page})=>{
  await page.setViewportSize({width:320,height:660});
  const fixture=report(),r=fixture.wrapped[2026];
  r.minutes=46;r.days_played=1;r.top_games[0].name="星🌟".repeat(70);
  await stub(page);
  await page.addInitScript(()=>{
    let blocked=true;
    navigator.share=async()=>{if(blocked){blocked=false;throw new Error("permission denied");}};
  });
  await open(page,{data:fixture,language:"de"});
  await page.click("#wrapped-open");
  await page.click(".wr-send");
  const box=panel(page);
  await box.getByRole("checkbox").check();
  await expect(box.locator("canvas")).toHaveAccessibleName(/Spielzeit · 46m/);
  await button(page,"Link kopieren").click();
  expect(fields(await page.evaluate(()=>window.links[0]))).toEqual(["2026",46,1,217,"星🌟".repeat(48),"de"]);
  await button(page,"Bild teilen").click();
  await expect(box).toContainText("Teilen fehlgeschlagen");
  await button(page,"Bild teilen").click();
  await expect(box).not.toContainText("Teilen fehlgeschlagen");
  await expect(box.locator("a[download]")).toBeVisible();
  expect(await box.evaluate(el=>el.scrollWidth-el.clientWidth)).toBe(0);
  await noErrors(page);
});

test("file support is checked for the recorded video before sharing it",async({page})=>{
  await stub(page);
  await page.addInitScript(()=>{navigator.canShare=({files:[file]})=>file.type.startsWith("video/");});
  await open(page,{data:report()});
  await page.click("#wrapped-open");
  await page.keyboard.press("End");
  await button(page,"Preview video").click();
  await button(page,"Create video").click();
  await expect(button(page,"Share video")).toBeVisible({timeout:20000});
  await button(page,"Share video").click();
  await expect.poll(()=>page.evaluate(()=>window.sent)).toEqual([
    expect.stringMatching(/^gameledger-wrapped-2026\.(webm|mp4)$/),expect.stringMatching(/^video\//),expect.any(Number)
  ]);
  await noErrors(page);
});

test("a cached renderer without the credit still displays and saves shared cards",async({page})=>{
  const {missing,errors}=await serve(page);
  await page.route("http://site.test/wrapped/card.js*",route=>route.fulfill({
    contentType:"text/javascript",
    body:"function wrappedSnapshot(canvas){canvas.setAttribute('aria-label','Rendered card')}"
  }));
  const payload=encodeURIComponent(JSON.stringify(["2026",48,2,0,"","en"]));
  await page.goto("http://site.test/wrapped/#v1="+payload);
  await expect(page.getByRole("img",{name:"Rendered card"})).toBeVisible();
  await expect(page.locator("#invalid")).toBeHidden();
  await expect(page.locator("#save")).toHaveAttribute("href",/^data:image\/png/);
  await expect(page.locator(".wr-credit")).toHaveCount(0);
  expect({missing,errors}).toEqual({missing:[],errors:[]});
});

test("the public page rejects malformed and out of range cards and handles a new fragment",async({page})=>{
  const {missing,errors}=await serve(page);
  const base="http://site.test/wrapped/#v1=";
  const good=["2026-02",48,2,0,"","fr"];
  const url=data=>base+encodeURIComponent(JSON.stringify(data));
  await page.goto(url(good));
  await expect(page.getByRole("img")).toHaveAccessibleName(/février 2026/);
  await expect(page.getByRole("link",{name:"Créé avec GameLedger · GitHub"})).toBeVisible();
  await page.goto(url(["2025",42,0,0,"","en"]));
  await expect(page.getByRole("img")).toBeVisible();
  for(const target of [url(["2026-02",42,0,0,"","en"]),url([...good,"extra"]),url(["2026-02",1,30,1,"","en"]),
    url(["2026-23",1,1,1,"","en"]),url(["2026",-4,1,1,"","de"]),url(["2026",10,1,1,"","xx"]),
    base+"%",base+"a".repeat(2000),base.slice(0,-3)]){
    await page.goto(target);
    await expect(page.locator("#invalid")).toBeVisible();
    await expect(page.locator(".wr-credit")).toHaveCount(0);
    await expect(page.locator("#invalid")).toHaveAttribute("lang","en");
    await expect(page.locator("#save")).not.toHaveAttribute("href",/.*/);
    await expect(page.locator("canvas")).toBeHidden();
  }
  expect({missing,errors}).toEqual({missing:[],errors:[]});
});

test("a late image export cannot offer the previous card, and unsupported images stay downloadable",async({page})=>{
  await page.addInitScript(()=>{
    const encode=HTMLCanvasElement.prototype.toBlob;
    window.exportsReady=[];
    HTMLCanvasElement.prototype.toBlob=function(done,...args){
      if(this.getAttribute("role")!=="img")return encode.call(this,done,...args);
      const index=window.exportsReady.length;
      window.exportsReady.push(null);
      encode.call(this,blob=>{window.exportsReady[index]=()=>done(blob);},...args);
    };
    window.probes=[];
    navigator.share=async()=>{};
    navigator.canShare=({files:[file],title})=>{if(title==="GameLedger Wrapped")window.probes.push(file.type);return false;};
  });
  await annual(page);
  await panel(page).getByRole("checkbox").check();
  await expect.poll(()=>page.evaluate(()=>window.exportsReady.filter(Boolean).length)).toBe(2);
  await page.evaluate(()=>window.exportsReady[0]());
  expect(await page.evaluate(()=>window.probes)).toEqual([]);
  await page.evaluate(()=>window.exportsReady[1]());
  expect(await page.evaluate(()=>window.probes)).toEqual(["image/png"]);
  await expect(button(page,"Share image")).toHaveCount(0);
  await expect(panel(page).locator("a[download]")).toHaveAttribute("href",/^data:image\/png/);
  await noErrors(page);
});
