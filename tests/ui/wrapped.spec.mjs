// Wrapped: a year in review to scroll through, with a card to save or share.
import { data, expect, noErrors, NOW, open, test, tvController } from "./fixtures.mjs";

const YEAR = new Date(NOW).getFullYear();
const months = Array.from({ length: 12 }, (_, i) => (i === 2 ? 600 : i * 10));
const REVIEW = {
  year: YEAR,
  partial: true,
  minutes: 6000,
  previous_minutes: 4800,
  change_minutes: 1200,
  days_played: 120,
  estimated_minutes: 600,
  top_games: [
    { platform: "steam", game_id: "1", name: "Starfall Tactics", minutes: 2400 },
    { platform: "xbox", game_id: "2", name: "Quiet Harbor", minutes: 1200 },
    { platform: "steam", game_id: "3", name: null, minutes: 300 },
  ],
  months,
  busiest_day: { day: `${YEAR}-03-07`, weekday: "Saturday", minutes: 410 },
  longest_session: { platform: "steam", game_id: "1", name: "Starfall Tactics", minutes: 245 },
  longest_streak: { days: 9, ended: `${YEAR}-03-09` },
  achievements: 1234,
  new_games: 7,
  genres: [
    { name: "Strategy", minutes: 3000 },
    { name: "RPG", minutes: 900 },
  ],
  time_of_day: "night",
  rarest: { platform: "steam", game_id: "1", name: "Iron Will", rarity: 0.8, game: "Starfall Tactics" },
};
const SPARSE = {
  ...REVIEW,
  year: YEAR - 1,
  partial: false,
  minutes: 60,
  previous_minutes: 60,
  days_played: 1,
  estimated_minutes: 0,
  top_games: [{ platform: "steam", game_id: "9", name: null, minutes: 60 }],
  months: [60, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
  busiest_day: null,
  longest_session: null,
  longest_streak: null,
  achievements: 0,
  new_games: 1,
  genres: [],
  time_of_day: null,
  rarest: null,
};
const dialog = (page) => page.getByRole("dialog");
const slides = (page) => page.locator("#wrapped .wr-slide");
const openIt = async (page) => {
  await page.getByRole("button", { name: "Wrapped" }).click();
  await expect(dialog(page)).toBeVisible();
};

test("the year in review, slide by slide, and a card to save", async ({ page }) => {
  await open(page, { data: data((d) => (d.wrapped = { [YEAR]: REVIEW, [YEAR - 1]: SPARSE })) });
  await openIt(page);
  await expect(dialog(page)).toHaveAccessibleName(`Your ${YEAR} in games`);
  await expect(page.getByRole("button", { name: String(YEAR) })).toHaveAttribute("aria-pressed", "true");
  await expect(slides(page)).toHaveCount(7);
  await expect(slides(page).nth(0)).toContainText(`Your ${YEAR} in games, so far`);
  await expect(slides(page).nth(0)).toContainText("100 h");
  await expect(slides(page).nth(0)).toContainText("of play over 120 days");
  await expect(slides(page).nth(0)).toContainText(`20 h more than ${YEAR - 1}`);
  await expect(slides(page).nth(0)).toContainText("10 h of it estimated from lifetime totals.");
  await expect(slides(page).nth(1)).toContainText("Starfall Tactics40 h");
  await expect(slides(page).nth(1).locator("li")).toHaveText(["Quiet Harbor20 h", "Unknown game5 h"]);
  await expect(slides(page).nth(2)).toContainText("March was your busiest month");
  await expect(slides(page).nth(2)).toContainText("Your biggest day was Saturday, Mar 7 (6h 50m)");
  await expect(slides(page).nth(3)).toContainText("9days in a row");
  await expect(slides(page).nth(3)).toContainText("4h 5mlongest session, Starfall Tactics");
  await expect(slides(page).nth(4)).toContainText("Mostly Strategy, RPG");
  await expect(slides(page).nth(4)).toContainText("You were a night owl.");
  await expect(slides(page).nth(5)).toContainText("1,234");
  await expect(slides(page).nth(5)).toContainText("7 games first recorded");
  await expect(slides(page).nth(5)).toContainText("Rarest unlock“Iron Will” in Starfall Tactics, held by 0.8% of players.");
  const card = slides(page).nth(6).getByRole("img");
  await expect(card).toHaveAttribute("src", /^blob:/);
  await expect(card).toHaveAccessibleName(`Your ${YEAR} in games: 100 h of play, top game Starfall Tactics`);
  const save = page.getByRole("link", { name: "Save image" });
  await expect(save).toHaveAttribute("download", `gameledger-wrapped-${YEAR}.png`);
  await expect(save).toHaveAttribute("href", /^blob:/);
  const size = await card.evaluate((img) => img.decode().then(() => [img.naturalWidth, img.naturalHeight]));
  expect(size).toEqual([1080, 1350]);

  // Last year: a quieter one, every optional part missing.
  await page.getByRole("button", { name: String(YEAR - 1) }).click();
  await expect(dialog(page)).toHaveAccessibleName(`Your ${YEAR - 1} in games`);
  await expect(slides(page)).toHaveCount(5); // no style or empty staying power slide
  await expect(slides(page).nth(0)).toContainText(`Your ${YEAR - 1} in games1 h`);
  await expect(slides(page).nth(0)).toContainText("of play over 1 day");
  await expect(slides(page).nth(0)).toContainText(`as much as ${YEAR - 2}`);
  await expect(slides(page).nth(0).locator(".wr-note")).toHaveCount(0);
  await expect(slides(page).nth(1)).toContainText("Unknown game1 h");
  await expect(slides(page).nth(1).locator("ol")).toHaveCount(0);
  await expect(slides(page).nth(2)).toContainText("1 h in January.");
  await expect(dialog(page).getByText("Staying power")).toHaveCount(0);
  await expect(slides(page).nth(3)).toContainText("0unlocked, and 1 game first recorded");
  await expect(slides(page).nth(3)).not.toContainText("Rarest");
  await expect(slides(page).nth(4).getByRole("img")).toHaveAccessibleName(
    `Your ${YEAR - 1} in games: 1 h of play, top game unknown`,
  );

  await page.keyboard.press("Escape");
  await expect(dialog(page)).toBeHidden();
  await expect(page.getByRole("button", { name: "Wrapped" })).toBeFocused();
  await noErrors(page);
});

test("less than last year, one-day streaks, a part of the style, and sharing", async ({ page }) => {
  await page.addInitScript(() => {
    window.shared = [];
    navigator.canShare = () => true;
    navigator.share = (what) => {
      window.shared.push(what.title);
      return Promise.reject(new Error("dismissed"));
    };
  });
  const less = {
    ...REVIEW,
    previous_minutes: 9000,
    estimated_minutes: 0,
    longest_streak: { days: 1, ended: `${YEAR}-03-09` },
    longest_session: { ...REVIEW.longest_session, name: null },
    genres: [],
    rarest: { ...REVIEW.rarest, game: null },
  };
  await open(page, { data: data((d) => (d.wrapped = { [YEAR]: less })) });
  await openIt(page);
  await expect(slides(page).nth(0)).toContainText(`50 h less than ${YEAR - 1}`);
  await expect(slides(page).nth(3)).toContainText("1day in a row");
  await expect(slides(page).nth(3)).toContainText("longest session, a game");
  await expect(slides(page).nth(4)).toContainText("You were a night owl.");
  await expect(slides(page).nth(5)).toContainText("in a game, held by");
  const share = page.getByRole("button", { name: "Share" });
  await expect(share).toBeVisible();
  await share.click();
  await expect.poll(() => page.evaluate(() => window.shared)).toEqual([`My ${YEAR} in games`]);
  await page.getByRole("button", { name: "Close Wrapped" }).click();

  const genresOnly = { ...REVIEW, time_of_day: null, previous_minutes: 0 };
  await open(page, { data: data((d) => (d.wrapped = { [YEAR]: genresOnly })) });
  await openIt(page);
  await expect(slides(page).nth(0)).not.toContainText(`than ${YEAR - 1}`);
  await expect(slides(page).nth(4)).toContainText("Mostly Strategy, RPG");
  await noErrors(page);
});

test("an empty year and a failed load", async ({ page }) => {
  await open(page, {
    data: data((d) => (d.wrapped = { [YEAR]: { ...SPARSE, year: YEAR, minutes: 0 } })),
    fail: {},
  });
  await openIt(page);
  await expect(slides(page)).toHaveCount(1);
  await expect(slides(page)).toContainText(`No measured play in ${YEAR}.`);
  await page.getByRole("button", { name: String(YEAR - 1) }).click(); // the harness has nothing for it
  await expect(slides(page)).toContainText("Wrapped could not load.");
  await page.keyboard.press("Escape");
  await open(page, { data: data((d) => (d.wrapped = { [YEAR]: REVIEW })), fail: { wrapped: true } });
  await openIt(page);
  await expect(slides(page)).toContainText("Wrapped could not load.Try again in a moment.");
  await page.keyboard.press("Escape");

  await noErrors(page);
});

test("Wrapped drops late answers after closing or switching years", async ({ page }) => {
  await open(page, { data: data((d) => (d.wrapped = { [YEAR]: REVIEW })), delay: { wrapped: 10000 } });
  await openIt(page);
  await expect(page.locator("#wrapped .wr-slides")).toHaveAttribute("aria-busy", "true");
  await expect(slides(page)).toHaveText(["Loading…"]);
  await page.getByRole("button", { name: "Close Wrapped" }).click();
  await page.clock.fastForward(11000);
  await openIt(page); // a second ask, then a third before it answers: only the last one lands
  await page.getByRole("button", { name: String(YEAR - 1) }).click();
  await page.getByRole("button", { name: String(YEAR) }).click();
  await page.clock.fastForward(11000);
  await expect(slides(page)).toHaveCount(7);
  await expect(page.locator("#wrapped .wr-slides")).not.toHaveAttribute("aria-busy", /.*/);
  await noErrors(page);
});

const report = (changes = {}) => data(d => {
  d.wrapped = { [YEAR]: { ...REVIEW, platforms: [{ platform: "steam", minutes: 4200 }, { platform: "xbox", minutes: 1800 }], ...changes } };
});

test("Wrapped moves by keyboard, playback and chapter controls and keeps the month selectable", async ({ page }) => {
  await open(page, { data: report() });
  await openIt(page);
  const active = page.locator("#wrapped .wr-slide[data-active]");
  const button = name => dialog(page).getByRole("button", { name, exact: true });
  await expect(button("Previous slide")).toBeDisabled();
  await button("Play slideshow").click();
  await page.clock.fastForward(7600);
  await expect(active).toContainText("20h 0m separated your top two games.");
  await button("Pause slideshow").click();
  await page.clock.fastForward(8000);
  await expect(active).toContainText("Your top game");
  await button("Previous slide").click();
  await button("Next slide").click();
  await page.keyboard.press("ArrowRight");
  await expect(active).toContainText("March was your busiest month");
  await active.getByRole("button", { name: /January/ }).click();
  await expect(active.locator(".wr-stamp")).toHaveText("0 h in January.");
  await page.keyboard.press("ArrowLeft");
  await expect(active).toContainText("Your top game");
  await button("Slide 5 of 8").click();
  await expect(active).toContainText("The all-rounder");
  await button("Slide 6 of 8").click();
  await expect(active).toContainText("70% of your play time");
  await expect(active.locator(".wr-platform")).toHaveText(["70 hSteam", "30 hXbox"]);
  await page.keyboard.press("End");
  await expect(active).toContainText("Share it");
  await button("Replay").click();
  await expect(active).toContainText("100 h");
  await page.keyboard.press("End");
  await button("Play slideshow").click();
  await expect(active).toContainText("100 h");
  await page.keyboard.press("Control");
  await page.keyboard.press("Home");
  await expect(button("Play slideshow")).toBeVisible();
  await page.keyboard.press("Escape");
  await noErrors(page);
});

test("swiping moves one slide at a time and leaves vertical scrolling alone", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 568 });
  await open(page, { data: report({ longest_streak: { days: 21 }, top_games: [REVIEW.top_games[0], REVIEW.top_games[0]] }) });
  await openIt(page);
  const frame = page.locator(".wr-slides");
  const swipe = async (x, y) => {
    await frame.dispatchEvent("touchstart", { touches: [{ identifier: 1, clientX: 150, clientY: 200 }] });
    await frame.dispatchEvent("touchend", { changedTouches: [{ identifier: 1, clientX: x, clientY: y }] });
  };
  await expect(frame.locator("[data-active]")).toContainText("100 h");
  await swipe(60, 200);
  await expect(frame.locator("[data-active]")).toContainText("Your top two games tied.");
  await swipe(240, 440);
  await swipe(152, 202);
  await expect(frame.locator("[data-active]")).toContainText("Your top game");
  await swipe(250, 200);
  await expect(frame.locator("[data-active]")).toContainText("100 h");
  await expect(frame).toContainText("The streak keeper");
  expect(await frame.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  await noErrors(page);
});

test("style reflects actual play time, including first plays and a single favourite", async ({ page }) => {
  for (const [changes, style] of [
    [{ new_games: 14 }, "The explorer"],
    [{ top_games: [{ ...REVIEW.top_games[0], minutes: 5100 }] }, "The loyalist"],
  ]) {
    await open(page, { data: report(changes) });
    await openIt(page);
    await expect(slides(page).nth(4)).toContainText(style);
    await page.keyboard.press("Escape");
    await noErrors(page);
  }
});

test("a delayed poster cannot replace the new year's download", async ({ page }) => {
  await page.addInitScript(() => {
    const encode = HTMLCanvasElement.prototype.toBlob;
    HTMLCanvasElement.prototype.toBlob = function (callback, ...args) {
      return encode.call(this, blob => setTimeout(() => callback(blob), 500), ...args);
    };
  });
  await open(page, { data: data(d => (d.wrapped = { [YEAR]: REVIEW, [YEAR - 1]: SPARSE })) });
  await openIt(page);
  await expect(slides(page)).toHaveCount(7);
  await page.getByRole("button", { name: String(YEAR - 1) }).click();
  await expect(slides(page)).toHaveCount(5);
  await page.clock.runFor(1000);
  const save = page.locator(".wr-actions a");
  await expect(save).toHaveAttribute("download", "gameledger-wrapped-" + (YEAR - 1) + ".png");
  await expect(save).toHaveAttribute("href", /^blob:/);
  await noErrors(page);
});

test("year picker opens historical Wrapped without swallowing selection keys",async({page})=>{
  await page.setViewportSize({width:320,height:640});
  await open(page,{data:data(d=>{
    d.summary.history_years=[YEAR,YEAR-1,2019];
    d.wrapped={[YEAR]:REVIEW,2019:{...SPARSE,year:2019,minutes:1}};
  })});
  await openIt(page);
  const picker=page.locator(".wr-year");
  await expect(picker.locator("option")).toHaveCount(3);
  await picker.press("End");
  await expect(page.locator("#wrapped .wr-slide[data-active]")).toContainText("Your 2019 in games");
  await expect(picker).toHaveValue("2019");
  await expect(slides(page).first()).toContainText("1m");
  expect(await page.locator(".wr-bar").evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
  await noErrors(page);
});

test("accuracy explains measured time, exclusions, copies and gaps without altering the story",async({page})=>{
  await page.setViewportSize({width:320,height:650});
  const copy={name:"Starfall Tactics",platform:"steam",game_id:"1",minutes:55};
  const accuracy={
    long_days:{"2026-02-02":72000},measured_seconds:6000,pc_seconds:1234,estimated_seconds:600,undated_minutes:130,
    games:[{...copy,minutes:100,copies:[copy,{...copy,platform:"epic",name:null,minutes:45}]}],
    estimates:[{...copy,name:null,minutes:10,copies:[copy]}],
    stream_overlap_seconds:132,overlap_seconds:61,overlap_days:{"2026-03-01":61},
    excluded:[{name:"<img src=x>",seconds:2300}],missing:[copy,{...copy,name:null}],
  };
  await open(page,{data:data(d=>{
    d.wrapped={[YEAR]:{...REVIEW,minutes:100,estimated_minutes:10,accuracy},
      [YEAR-1]:{...SPARSE,minutes:0,accuracy:{...accuracy,stream_overlap_seconds:0,long_days:{},measured_seconds:0,pc_seconds:0,missing:[],games:[],undated_minutes:null}}};
  })});
  await openIt(page);
  await expect(slides(page).first()).toContainText("1h 40m");
  await expect(slides(page).first()).toContainText("Measured play only");
  await page.getByRole('button',{name:"Play slideshow"}).click();
  const openReport=page.getByRole("button",{name:"Data accuracy"});
  await openReport.click();
  const report=page.locator("dialog.audit");
  await expect(report).toBeVisible();
  await expect(report).toContainText("1:40:00");
  await expect(report).toContainText("0:20:34");
  await expect(report).toContainText("2h 10m");
  await expect(report).toContainText("20:00:00");
  for(const summary of await report.locator('summary').all())await summary.click();
  await expect(report.getByText('Starfall Tactics · Steam')).toBeVisible();
  await expect(report.getByText("0:01:01").last()).toBeVisible();
  await expect(report.getByText("0:02:12")).toBeVisible();
  await expect(report.getByText("<img src=x>")).toBeVisible();
  await expect(report.locator("img")).toHaveCount(0);
  expect(await report.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
  await page.keyboard.press('Escape');
  await expect(openReport).toBeFocused();
  await expect(page.getByRole("button",{name:"Play slideshow"})).toBeVisible();
  await page.getByRole("button",{name:String(YEAR-1)}).click();
  await openReport.click();
  await expect(report).toContainText("0:00:00");
  await expect(report).not.toContainText("Missing durations");
  await report.getByRole("button",{name:"Close"}).click();
  await expect(report).toHaveCount(0);
  await noErrors(page);
});

test("TV mode moves one Wrapped slide at a time without moving focus", async ({page})=>{
  await open(page,{data:report()});
  const press=await tvController(page);
  await page.click("#television");
  await openIt(page);
  const pos=page.locator(".wr-position");
  const play=page.locator(".wr-play");
  await expect(pos).toHaveText("1 / 8");
  await play.focus();
  await page.keyboard.press("Control+ArrowRight");
  await expect(pos).toHaveText("1 / 8");
  await expect(play).toBeFocused();
  await press(0);
  await expect(play).toHaveAccessibleName("Pause slideshow");
  await press(15);
  await expect(pos).toHaveText("2 / 8",{timeout:1500});
  await expect(play).toHaveAccessibleName("Play slideshow");
  await expect(play).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(pos).toHaveText("3 / 8");
  await expect(play).toBeFocused();
  await press(14);
  await expect(pos).toHaveText("2 / 8");
  await page.keyboard.press("Home");
  await press(14);
  await expect(pos).toHaveText("1 / 8");
  await page.keyboard.press("End");
  await press(15);
  await expect(pos).toHaveText("8 / 8");
  await press(1);
  await expect(dialog(page)).toBeHidden();
  await expect(page.locator("#television")).toHaveAttribute("aria-pressed","true");
  await noErrors(page);
});

for (const role of ["admin","viewer","disconnected"]) {
  test("missing durations show dated copies and available recovery paths for "+role, async({page})=>{
    await page.setViewportSize({width:320,height:660});
    const missing=[
      {platform:"steam",game_id:"1",name:"Starfall",last_day:"2026-10-09"},
      {platform:"steam",game_id:"2",name:"LongTitle".repeat(10),last_day:"2026-03-15"},
      {platform:"epic",game_id:"x",name:"Starfall",last_day:"2026-06-29"},
      {platform:"pc",game_id:"pn-123",name:"Ember",last_day:"2026-01-01"},
      {platform:"pc",game_id:"local",name:"Other",last_day:"2026-01-02"},
      {platform:"xbox",game_id:"3",name:"Quest",last_day:"2026-01-03"},
    ];
    const accuracy={missing,long_days:{},measured_seconds:360000,pc_seconds:0,estimated_seconds:0,
      undated_minutes:15,games:[],estimates:[],stream_overlap_seconds:0,overlap_seconds:0,overlap_days:{},excluded:[]};
    await open(page,{user:{id:role,is_admin:role!=="viewer"},data:data(d=>{
      d.summary.playnite=role!=="disconnected";
      d.summary.configured.steam=role!=="disconnected";
      d.wrapped={[YEAR]:{...REVIEW,accuracy}};
    })});
    const report=page.locator("dialog.audit");
    const show=async()=>{
      await openIt(page);
      await page.getByRole("button",{name:"Data accuracy"}).click();
      await report.getByText("Missing durations").click();
    };
    await show();
    const groups=report.locator(".audit-source");
    await expect(groups).toHaveCount(5);
    const steam=groups.filter({has:page.getByRole("heading",{name:"Steam"})});
    await expect(steam.locator("time").first()).toHaveText("Oct 9, 2026");
    await expect(steam.locator("time").last()).toHaveAttribute("datetime","2026-03-15");
    await expect(report.getByText("Starfall",{exact:true})).toHaveCount(2);
    await expect(groups.getByText(/No supported history file/)).toHaveCount(2);
    expect(await report.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
    if(role!=="admin"){
      await expect(groups.getByRole("button")).toHaveCount(role==="viewer"?0:1);
      await expect(steam.getByRole("button")).toHaveCount(0);
    }else{
      for(const [source,action,input] of [
        ["Steam","Steam process log","Steam process log"],
        ["Epic","PC play history","PC history file"],
        ["Playnite","Playnite history","GameActivity files"],
      ]){
        if(source!=="Steam")await show();
        await groups.filter({has:page.getByRole("heading",{name:source})}).getByRole("button",{name:action}).click();
        const field=page.locator("#settings").getByLabel(input);
        await expect(field).toBeFocused();
        await expect(field).toBeInViewport();
        await expect(field).toHaveValue("");
        await expect(report).toHaveCount(0);
        await expect(page.locator("#wrapped")).not.toBeVisible();
        await page.keyboard.press("Escape");
        await expect(page.locator("#settings")).not.toBeVisible();
      }
    }
    await noErrors(page);
  });
}

test("the poster preserves type proportions and reserves room for artwork and long genres", async ({page})=>{
  await page.addInitScript(()=>{
    const draw=CanvasRenderingContext2D.prototype.fillText;
    window.poster=[];
    CanvasRenderingContext2D.prototype.fillText=function(text,left,y,...limits){
      if(this.canvas.width===1080&&this.canvas.height===1350){
        const m=this.measureText(text);
        window.poster.push({text,left:left-m.actualBoundingBoxLeft,right:left+m.actualBoundingBoxRight,
          top:y-m.actualBoundingBoxAscent,bottom:y+m.actualBoundingBoxDescent,limits});
      }
      return draw.call(this,text,left,y,...limits);
    };
  });
  const accuracy={missing:[],long_days:{},measured_seconds:478560,pc_seconds:0,estimated_seconds:0,
    undated_minutes:0,games:[],estimates:[],stream_overlap_seconds:0,overlap_seconds:0,overlap_days:{},excluded:[]};
  await open(page,{data:data(d=>{
    d.wrapped={[YEAR]:{...REVIEW,accuracy,minutes:7976,days_played:105,
      genres:[{name:"Action & adventure"}],top_games:[{...REVIEW.top_games[0],name:"Velocity Arena®"}]}};
  })});
  await openIt(page);
  await page.keyboard.press("End");
  await expect(page.locator(".wr-poster")).toHaveAttribute("src",/^blob:/);
  const rows=await page.evaluate(()=>window.poster);
  const time=rows.find(row=>row.text==="132h 56m");
  expect(time.right).toBeLessThan(610);
  expect(time.bottom-time.top).toBeGreaterThan(55);
  const genre=rows.filter(row=>row.left>660&&row.top>949&&row.bottom<1080);
  expect(genre.map(row=>row.text).join(" ")).toBe("Action & adventure");
  expect(genre).toHaveLength(2);
  expect(genre[0].bottom).toBeLessThan(genre[1].top);
  for(const row of rows){
    expect(row.limits).toEqual([]);
    expect(row.left).toBeGreaterThan(24);
    expect(row.right).toBeLessThan(1056);
  }
  await noErrors(page);
});

test("Steam verified minutes appear once and individual months can be excluded and restored",async({page})=>{
  await page.setViewportSize({width:360,height:740});
  const game={game_id:"1",platform:"steam",name:"Starfall Tactics",minutes:30};
  const accuracy={measured_seconds:1800,pc_seconds:900,estimated_seconds:60,verified_seconds:1800,
    verified_games:[{...game,copies:[game]}],replay_months:[{...game,month:YEAR+"-02",seconds:1800,excluded:false}],
    long_days:{},games:[],estimates:[],missing:[],excluded:[],overlap_days:{},overlap_seconds:0,undated_minutes:0};
  await open(page,{data:data(d=>{
    d.summary.can_correct=true;
    d.wrapped={[YEAR]:{...SPARSE,year:YEAR,accuracy}};
  })});
  await openIt(page);
  await expect(slides(page).first()).toContainText("1 measured day");
  await expect(slides(page).first()).toContainText("Includes 30m from Steam Replay");
  await page.getByRole("button",{name:"Data accuracy"}).click();
  const report=page.locator("dialog.audit");
  await expect(report.locator(".audit-total strong")).toHaveText("1:00:00");
  await report.getByText("Steam verified",{exact:true}).click();
  await expect(report.getByText("Starfall Tactics · Steam")).toBeVisible();
  await report.getByText("Review Steam months").click();
  expect(await report.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBe(true);
  await report.getByRole("button",{name:/Exclude from Wrapped/}).click();
  await expect(report.locator(".audit-total strong")).toHaveText("0:30:00");
  await report.getByText("Review Steam months").click();
  await report.getByRole("button",{name:/Restore/}).click();
  await expect(report.locator(".audit-total strong")).toHaveText("1:00:00");
  await noErrors(page);
});

test("Replay-only year keeps days at zero and respects editing permissions and conflicts",async({page})=>{
  const accuracy={measured_seconds:0,pc_seconds:0,estimated_seconds:0,verified_seconds:45,
    verified_games:[],replay_months:[{game_id:"2",name:null,month:YEAR+"-01",seconds:45,excluded:false}],
    long_days:{},games:[],estimates:[],missing:[],excluded:[],overlap_days:{},overlap_seconds:0,undated_minutes:0};
  for(const canEdit of [false,true]){
    await open(page,{fail:{replay_exclusion:true},data:data(d=>{
      d.summary.can_correct=canEdit;
      d.wrapped={[YEAR]:{...SPARSE,year:YEAR,minutes:1,days_played:0,accuracy}};
    })});
    await openIt(page);
    await expect(slides(page).first()).toContainText("0 measured days");
    await expect(slides(page).first()).toContainText("Includes 45s from Steam Replay");
    await page.getByRole("button",{name:"Data accuracy"}).click();
    const report=page.locator("dialog.audit");
    await report.getByText("Review Steam months").click();
    const button=report.getByRole("button",{name:/Exclude from Wrapped/});
    if(canEdit){
      await button.click();
      await expect(report).toContainText("Could not save");
      await expect(button).toBeEnabled();
    }else await expect(button).toHaveCount(0);
    await noErrors(page);
  }
});
