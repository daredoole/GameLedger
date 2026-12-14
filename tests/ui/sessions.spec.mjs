import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const user = { id: "reader" }, key = "game_ledger_library_default";
const at = Date.parse("2026-12-09T01:00:00-05:00") / 1000;
const session = {
  name: "Starfall Tactics", game_id: "900001", platform: "steam", device: "Steam Deck",
  start: at, end: at + 14400, source: "steam_log",
};
const detail = async page => {
  await page.click("#hero .game-link");
  await page.locator("#modal .sessions button").first().click();
};
const screen = {
  name: "screen.png", mimeType: "image/png",
  buffer: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==", "base64"),
};

test("session highlights exclude the end boundary, explain flags and preserve private notes across devices", async ({ page }) => {
  const fixture = data(d => {
    d.sessions[371] = [
      ...Array.from({ length: 5 }, (_, i) => ({ ...session, start: at - (i+1)*86400, end: at - (i+1)*86400 + 1800 })),
      { ...session, platform: "xbox", game_id: "1A2B3C4D", name: "Velocity Circuit", start: at - 900, end: at + 1200 },
      { ...session, name: null, game_id: "other", start: at + 5, end: at + 65 },
      session, { ...session, start: session.end, end: session.end + 100 },
    ];
    const game = d.game["steam/900001"];
    game.sessions = [session];
    game.achievements = [60, 0, 14400, -1].map(n => ({
      ach_id: String(n), name: n === 0 ? "" : "Win " + n, unlocked: 1, unlocked_at: at + n,
    }));
  });
  await open(page, { views: true, user, data: fixture });
  await detail(page);
  await expect(page.locator(".session-alerts p")).toHaveCount(3);
  await expect(page.locator(".session-alerts")).toContainText("usual 30m");
  await expect(page.locator(".session-alerts")).toContainText("20m overlaps with Velocity Circuit");
  await expect(page.locator(".session-game")).toContainText("4h 0m");
  await expect(page.locator(".session-awards b")).toHaveText(["Achievement", "Win 60"]);
  const editor = page.locator(".session-editor");
  const file = editor.locator("input");
  await file.setInputFiles({ ...screen, mimeType: "text/plain" });
  await expect(editor.locator("output")).toContainText("PNG");
  await file.setInputFiles(screen);
  await editor.locator(".session-picture button").first().click();
  await expect(page.locator("#shot img")).toHaveAttribute("src", /^data:image/);
  await page.click("#shot .m-close");
  const note = "Found <strong>north</strong> gate";
  await editor.locator("textarea").fill(note);
  await editor.getByText("Save", { exact: true }).click();
  await expect(editor.locator("output")).toHaveText("Saved");
  const userData = await page.evaluate(() => structuredClone(window.userData));
  expect(Object.values(userData[key].sessionNotes)[0].text).toEqual(note);
  await page.evaluate(() => localStorage.clear());
  await open(page, { views: true, user, userData, data: fixture });
  await detail(page);
  await expect(editor.locator("textarea")).toHaveValue(note);
  await editor.getByText("Remove").click();
  await editor.locator("textarea").fill("");
  await editor.getByText("Save", { exact: true }).click();
  await expect(editor.locator("output")).toHaveText("Saved");
  expect(await page.evaluate(k => window.userData[k].sessionNotes, key)).toEqual({});
  await page.click("#session header button");
  await expect(page.locator("#modal")).toBeVisible();
  await noErrors(page);
});

test("timeline details still work when unlocks and account sync are unavailable", async ({ page }) => {
  const fixture = data(d => { d.sessions[371] = [{ ...session, name: null, source: "live" }]; });
  await open(page, { views: true, user, data: fixture, fail: { game: true, save_preferences: true } });
  await page.click("[aria-controls=activity]");
  await page.click("#timeline summary");
  await page.locator("#events .event-row .btn").first().click();
  await expect(page.locator(".session-awards")).toHaveText("Unlocks unavailable.");
  await page.fill("#session textarea", "Try again later");
  await page.click(".session-editor .tools-line button");
  await expect(page.locator(".session-editor output")).toContainText("account sync");
  await noErrors(page);
});

test("drilling into a session on a phone keeps the original breakdown and demo read-only", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 740 });
  await open(page, { views: true, user: { id: "demo" }, data: data(d => { d.sessions[371] = [session]; }) });
  await page.click("[aria-controls=activity]");
  await page.locator("#daily .bar-hit").last().press("Enter");
  await page.click("[data-section=daily] .selection button");
  await page.locator(".session-log button").first().click();
  await expect(page.locator(".session-alerts")).toBeEmpty();
  await page.fill("#session textarea", "Test");
  await page.click(".session-editor .tools-line button");
  await expect(page.locator(".session-editor output")).toHaveText("Preview only");
  expect(await page.locator("#session .studio-scroll").evaluate(e => e.scrollWidth <= e.clientWidth)).toBe(true);
  await page.keyboard.press("Escape");
  await expect(page.locator("#studio")).toBeVisible();
  await noErrors(page);
});

test("compare copies, platforms and dates independently without changing Insights", async ({ page }) => {
  const fixture = data(d => {
    const row = { platform: "steam", name: session.name, id: session.game_id, day: "2026-12-09", minutes: 15 };
    d.daily[371] = d.daily[9200] = [{ ...row, day: "2026-11-01" }, row, { ...row, src: "imported" }, { ...row, est: true },
      { ...row, kind: "month", est: true }, { ...row, id: "other", minutes: 5 }, { ...row, platform: "xbox" }];
    d.sessions[371] = d.sessions[9200] = [session, { ...session, game_id: "other" }];
    d.daily[9200].unshift({ ...row, day: "2003-12-09" });
  });
  await page.setViewportSize({ width: 320, height: 740 });
  await open(page, { views: true, user, data: fixture });
  await page.click("[aria-controls=activity]");
  await page.click("#compare-play");
  const a = page.locator(".compare-controls fieldset").first(), b = page.locator(".compare-controls fieldset").last();
  const totals = page.locator(".compare-row").first().locator("b");
  await expect(totals).toHaveText(["1h 20m", "15m"]);
  await a.locator("select").nth(1).selectOption("/game/steam/900001");
  await expect(totals).toHaveText(["1h 0m", "15m"]);
  await expect(page.locator(".compare-row").nth(3).locator("b")).toHaveText(["1", "0"]);
  await page.click(".compare-toggle input");
  await expect(totals).toHaveText(["30m", "15m"]);
  await a.locator("select").first().selectOption("xbox");
  await expect(totals).toHaveText(["15m", "15m"]);
  await b.locator("input").first().fill("2026-12-09");
  await expect(page.locator(".compare-result")).toContainText("Choose an end date");
  await b.locator("input").last().fill("");
  await b.locator("input").last().fill("2026-12-09");
  await expect(totals).toHaveText(["15m", "50m"]);
  expect(await page.locator("#studio .studio-scroll").evaluate(e => e.scrollWidth <= e.clientWidth)).toBe(true);
  await page.keyboard.press("Escape");
  await expect(page.locator("#date-start")).toHaveValue("2026-11-10");
  await page.click('#f-range [data-v="all"]');
  await expect(page.locator("#date-start")).not.toHaveValue("2026-11-10");
  await page.click("#compare-play");
  await expect(a.locator("input").first()).toHaveValue("2003-12-09");
  await expect(b.locator("input").first()).toHaveValue("2003-12-09");
  await noErrors(page);
});

test("annual comparisons can retry older history and ignore a late response after switching tools", async ({ page }) => {
  await open(page, { views: true, user });
  await page.click("[aria-controls=activity]");
  await page.click('#f-range [data-v="365"]');
  await page.evaluate(() => { window.__GL__.fail.sessions = true; });
  await page.click("#compare-play");
  await expect(page.locator("#studio .studio-scroll button")).toHaveText("Retry");
  await page.evaluate(() => { delete window.__GL__.fail.sessions; });
  await page.click("#studio .studio-scroll button");
  await expect(page.locator(".compare-controls fieldset").last().locator("input").first()).toHaveValue("2024-12-10");
  await page.keyboard.press("Escape");
  await page.evaluate(() => { window.__GL__.delay.sessions = 6000; });
  await page.click("#compare-play");
  await page.keyboard.press("Escape");
  await page.click("#story");
  await page.clock.runFor(6100);
  await expect(page.locator("#studio .month-nav")).toBeVisible();
  await noErrors(page);
});

test("shorter session previews use ledger midnight, preserve independent totals and never write", async ({ page }) => {
  const split = at + 3600, end = split + 7200;
  const fixture = data(d => {
    d.game["steam/900001"].sessions = [
      { id: 1, start: at, end, open: 1 },
      { id: 2, start: at, end: at + 60, open: 0 },
      { id: 3, start: at, end, open: 0 },
    ];
    d.session_preview = { 3: [
      { day: "2026-12-08", start: at, end: split, other: 600, minutes: 0 },
      { day: "2026-12-09", start: split, end, other: 0, minutes: 90 },
    ] };
  });
  await page.setViewportSize({ width: 320, height: 740 });
  await open(page, { views: true, user, data: fixture, fail: { session_preview: true } });
  await detail(page);
  await expect(page.locator("#session .trim")).toHaveCount(0);
  await page.keyboard.press("Escape");
  const recent = page.locator("#modal .sessions button");
  await recent.nth(1).click();
  await expect(page.locator("#session .trim")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await recent.last().click();
  const trim = page.locator("#session .trim");
  await trim.locator("summary").press("Enter");
  await expect(trim).toContainText("Session unavailable");
  await page.evaluate(() => { delete window.__GL__.fail.session_preview; });
  await trim.getByText("Retry").click();
  const bar = trim.getByRole("slider");
  await expect(trim.locator("strong")).toHaveText(["2h 0m → 1h 59m"]);
  await bar.press("End");
  await expect(trim.locator("output b")).toHaveText("Session length · 3h 0m → 1m");
  await expect(trim.locator("strong")).toHaveText(["1h 10m → 11m", "2h 0m → 1h 30m"]);
  await expect(trim.locator("small")).toContainText("Daily record keeps at least 1h 30m");
  await trim.locator("summary").click();
  await trim.locator("summary").click();
  await expect(bar).toHaveValue("179");
  await expect(page.locator(".session-game strong")).toHaveText("3h 0m");
  expect(await page.locator("#session .studio-scroll").evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  const calls = await page.evaluate(() => window.calls.filter(m => /session_preview|save_preferences/.test(m.type)));
  expect(calls.filter(c => c.type.endsWith("session_preview")).map(c => c.session_id)).toEqual([3, 3]);
  expect(calls.some(c => c.type.endsWith("save_preferences"))).toBe(false);
  await noErrors(page);
});

test("developer preview selects daily evidence for the requested session", async ({ page }) => {
  const fixture = data(d => {
    d.game["steam/900001"].sessions = [{ id: 3, start: at, end: at + 3600, open: 0 }];
    d.session_preview = {
      1: [{ day: "2026-12-08", start: at, end: at + 3600, other: 0, minutes: 80 }],
      3: [{ day: "2026-12-09", start: at, end: at + 3600, other: 0, minutes: 10 }],
    };
  });
  await page.route("http://ledger.test/tools/preview/demo.json", route => route.fulfill({ json: fixture }));
  await page.goto("http://ledger.test/tools/preview/index.html");
  await detail(page);
  await page.click("#session .trim summary");
  await expect(page.locator("#session .trim strong")).toHaveText("1h 0m → 59m");
  expect(await page.evaluate(() => window.previewErrors)).toEqual([]);
});

test("the linked player can confirm, cancel and undo without losing unsaved session notes", async ({ page }) => {
  const d = data(d => {
    d.summary.can_correct = true;
    d.game["steam/900001"].sessions = [{ ...session, id: 3, open: 0, revision: 0 }];
    d.session_preview = {3: [{ day: "2026-12-09", start: at, end: session.end, other: 0, minutes: 0 }]};
    d.correct_session = { end: at + 60, revision: 1, original_end: session.end };
  });
  await page.setViewportSize({ width: 320, height: 700 });
  await open(page,{views:true,user,data:d});
  await detail(page);
  const dialog=page.locator("#session");
  const action=name=>dialog.getByRole("button",{name,exact:true}).click();
  await dialog.locator("textarea").fill("Keep this draft");
  await dialog.locator("summary").click();
  await dialog.getByRole("slider").press("End");
  await action("Apply correction");
  await expect(dialog.locator(".correction p")).toContainText("4h 0m to 1m");
  await action("Cancel");
  await expect(dialog.getByRole("slider")).toBeEnabled();
  await action("Apply correction");
  await action("Confirm change");
  await expect(dialog.locator(".session-game strong")).toHaveText("1m");
  await expect(dialog.locator(".restorable")).toContainText("4h 0m");
  await expect(dialog.locator("textarea")).toHaveValue("Keep this draft");
  await action("Undo correction");
  await action("Cancel");
  await page.evaluate(() => {window.__GL__.fail.correct_session=true;});
  await action("Undo correction");
  await action("Confirm change");
  await expect(dialog.locator(".correction p")).toContainText("Could not confirm");
  await action("Cancel");
  await page.evaluate(end => {
    delete window.__GL__.fail.correct_session;
    window.__GL__.data.correct_session={end,revision:2,original_end:null};
  },session.end);
  await action("Undo correction");
  await action("Confirm change");
  await expect(dialog.locator(".session-game strong")).toHaveText("4h 0m");
  await expect(dialog.locator("textarea")).toHaveValue("Keep this draft");
  expect(await page.evaluate(()=>window.calls.filter(c=>c.type.endsWith("correct_session")).map(c=>[c.remove,c.revision]))).toEqual([[239,0],[0,1],[0,1]]);
  await noErrors(page);
});

test("unlinked users can inspect corrections but cannot undo them", async ({ page }) => {
  const d=data(d=>{ d.game["steam/900001"].sessions=[{ ...session,id:5,original_end:session.end+60 }]; });
  await open(page,{views:true,user,data:d});
  await detail(page);
  await expect(page.locator(".restorable")).toContainText("4h 1m");
  await expect(page.locator(".correction")).toHaveCount(0);
  await noErrors(page);
});

test("a late confirmation cannot reopen a session or overwrite a newly selected session",async({page})=>{
  const d=data(d=>{
    d.summary.can_correct=true;
    d.game["steam/900001"].sessions=[{ ...session,id:5,original_end:session.end+60 },session];
    d.correct_session={end:session.end+60,revision:2,original_end:null};
  });
  await open(page,{views:true,user,data:d,delay:{correct_session:6000}});
  for(const reopen of [true,false]){
    await detail(page);
    await page.click("#session .correction button");
    await page.click("#session .correction button:last-child");
    await page.keyboard.press("Escape");
    if(reopen)await page.locator("#modal .sessions button").last().click();
    else{
      await page.keyboard.press("Escape");
      await page.click("#hero .game-link");
      await expect(page.locator("#modal .sessions")).toBeVisible();
    }
    await page.clock.runFor(6100);
    if(reopen){
      await expect(page.locator(".session-game strong")).toHaveText("4h 0m");
      await page.keyboard.press("Escape");
    }
    await expect(page.locator("#modal .sessions")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator("#session")).toBeHidden();
  }
  await noErrors(page);
});
