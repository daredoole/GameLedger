// A PDF is the complete local story, independent of the short card's privacy switch.
import { readFileSync } from "node:fs";
import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const fixture = () => data(d => {
  const top = {platform:"steam",game_id:"900001",name:"Starfall Tactics and the Lost City of the Northern Lights",minutes:300};
  d.wrapped = {2026:{
    year:2026,partial:true,minutes:460,days_played:4,achievements:2,new_games:1,
    genres:[{name:"Strategy"}],platforms:[{platform:"steam",minutes:460}],
    top_games:[top,{...top,game_id:"900002",name:"Neon Drift",minutes:160}],
    story_seconds:{"2026-12-01":3600,"2026-12-02":5400,"2026-12-03":7200,"2026-12-05":11400},
    previous_story_seconds:{},months:[...Array(11).fill(0),460],
    longest_session:top,rarest:{name:"A very long name ".repeat(6),game:top.name,rarity:1.4}
  }};
  d.daily[371]=[1,2,3,5].map(day=>({platform:"steam",id:"900001",name:top.name,day:"2026-12-0"+day,minutes:day*30}));
});
const save=page=>page.locator(".story-download button");

for(const monthly of [false,true]){
  test("one scrolling PDF with every "+(monthly?"monthly":"annual")+" slide",async({page})=>{
    await page.setViewportSize({width:320,height:640});
    await open(page,{data:fixture(),language:monthly?"de":"en"});
    if(monthly){
      await page.click("#story");
      await page.click(".month-watch");
    }else await page.click("#wrapped-open");
    await page.keyboard.press("End");
    const last=page.locator("#wrapped .wr-slide").last();
    await expect(last.locator(".wr-credit")).toHaveAttribute("href","https://github.com/daredoole/GameLedger");
    await expect(last.locator(".wr-credit")).toBeInViewport({ratio:1});
    expect(await last.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
    await page.click(".wr-send");
    const count=await page.locator("#wrapped .wr-slide").count();
    expect(count).toBeGreaterThanOrEqual(monthly?3:9);
    const dialog=page.locator(".wr-send-dialog");
    expect(await dialog.evaluate(el=>el.scrollWidth<=el.clientWidth)).toBe(true);
    const credit=dialog.getByRole("link",{name:monthly?"Erstellt mit GameLedger · GitHub":"Made with GameLedger · GitHub"});
    await expect(credit).toHaveAttribute("href","https://github.com/daredoole/GameLedger");
    await expect(credit).toHaveAttribute("rel","noopener noreferrer");
    await expect(credit).toHaveAttribute("target","_blank");
    const wait=page.waitForEvent("download");
    await save(page).click();
    const file=await wait;
    expect(file.suggestedFilename()).toBe("gameledger-wrapped-2026"+(monthly?"-12":"")+".pdf");
    const path=test.info().outputPath(file.suggestedFilename());
    await file.saveAs(path);
    const pdf=readFileSync(path).toString("latin1");
    expect(pdf.startsWith("%PDF-1.4")).toBe(true);
    expect(pdf.match(/\/Type \/Page\b/g)).toHaveLength(1);
    expect(pdf).toContain("/Count 1");
    expect(pdf.match(/\/Subtype \/Image/g)).toHaveLength(count);
    expect(pdf).toContain("/Annots ["+(count+5)+" 0 R]");
    expect(pdf.match(/\/Subtype \/Link/g)).toHaveLength(1);
    expect(pdf).toContain("/Rect [96 34 624 136] /Border [0 0 0]");
    expect(pdf).toContain("/A << /S /URI /URI (https://github.com/daredoole/GameLedger) >>");
    expect(pdf).not.toContain("/JavaScript");
    const start=Number(pdf.match(/startxref\n(\d+)\n%%EOF/)[1]);
    const table=pdf.slice(start).split("\n");
    expect(table.slice(0,2)).toEqual(["xref","0 "+(count+6)]);
    for(let i=1;i<=count+5;i++)expect(pdf.slice(Number(table[i+2].slice(0,10))).startsWith(i+" 0 obj")).toBe(true);
    const height=Number(pdf.match(/\/MediaBox \[0 0 720 (\d+)\]/)[1]);
    expect(height).toBeLessThanOrEqual(14400);
    let remaining=height;
    const images=[...pdf.matchAll(/q 720 0 0 (\d+) 0 (\d+) cm \/S(\d+) Do Q/g)];
    expect(images).toHaveLength(count);
    images.forEach(([,h,y,id],i)=>{
      remaining-=Number(h);
      expect(Number(y)).toBe(remaining);
      expect(Number(id)).toBe(i);
    });
    expect(remaining).toBe(0);
    await noErrors(page);
  });
}

test("failed encoding leaves the card usable and closing cancels a retry",async({page})=>{
  await page.addInitScript(()=>{
    const encode=HTMLCanvasElement.prototype.toBlob;
    let first=true;
    HTMLCanvasElement.prototype.toBlob=function(done,type,...args){
      if(type!=="image/jpeg")return encode.call(this,done,type,...args);
      if(first){first=false;done(null);}
      else window.finishStrip=()=>done(new Blob(["late"],{type}));
    };
  });
  await open(page,{data:fixture()});
  await page.click("#wrapped-open");
  await page.click(".wr-send");
  await save(page).click();
  await expect(page.locator(".story-download")).toContainText("Could not create the PDF");
  await expect(page.locator(".wr-send-dialog a[download]")).toHaveAttribute("href",/^data:image\/png/);
  await save(page).click();
  await expect(save(page)).toBeDisabled();
  await page.keyboard.press("Escape");
  await expect(page.locator(".story-download")).toHaveCount(0);
  await page.evaluate(()=>window.finishStrip());
  await expect(page.locator("#wrapped")).toBeVisible();
  await noErrors(page);
});
