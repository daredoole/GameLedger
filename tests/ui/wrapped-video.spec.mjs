import { data, expect, noErrors, open, test, tvController } from "./fixtures.mjs";

const report = () => data(d => {
  d.daily[371] = [{ day: "2026-12-01", platform: "steam", id: "900001", name: "Starfall Tactics", minutes: 125 }];
  d.wrapped = { 2026: {
    year: 2026, minutes: 125, days_played: 2, achievements: 3, new_games: 1, genres: [],
    top_games: [{ platform: "steam", game_id: "900001", name: "Starfall Tactics", minutes: 125 }],
    months: [125, ...Array(11).fill(0)],
  } };
});
const button = (page, name) => page.getByRole("button", { name, exact: true });
async function share(page) {
  await open(page, { data: report() });
  await page.click("#wrapped-open");
  await page.keyboard.press("End");
  await expect(page.getByRole("link", { name: "Save image" })).toHaveAttribute("href", /^blob:/);
}
test("a local video contains only the selected cards and plays before saving", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 780 });
  await share(page);
  const preview = button(page, "Preview video");
  await preview.click();
  const strip = page.locator(".film-strip");
  const cards = strip.getByRole("img");
  await expect(cards).toHaveCount(3);
  await expect(cards.nth(0)).toHaveAccessibleName("Play time · 2h 5m");
  await expect(cards.nth(1)).toHaveAccessibleName("Days played · 2");
  await expect(cards.nth(2)).toHaveAccessibleName("Achievements · 3");
  const opt = page.getByRole("checkbox", { name: /Include top game/ });
  await expect(opt).not.toBeChecked();
  await opt.check();
  await expect(cards.nth(2)).toHaveAccessibleName("Top game · Starfall Tactics");
  expect(await strip.evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0);
  await opt.uncheck();
  await expect(cards).toHaveCount(3);
  await button(page, "Create video").click();
  await expect(opt).toBeDisabled();
  await expect(page.getByRole("progressbar", { name: "Creating video…" })).toBeVisible();
  const save = page.getByRole("link", { name: "Save video" });
  await expect(save).toBeVisible({ timeout: 20000 });
  const player = page.locator(".film-output video");
  await expect.poll(() => player.evaluate(el => [el.videoWidth, el.videoHeight])).toEqual([720, 1280]);
  await expect(player).toHaveAttribute("controls", "");
  await button(page, "Play video").click();
  await expect.poll(() => player.evaluate(el => el.currentTime)).toBeGreaterThan(0);
  await button(page, "Pause video").click();
  await expect(button(page, "Play video")).toBeVisible();
  const wait = page.waitForEvent("download");
  await save.click();
  const download = await wait;
  expect(download.suggestedFilename()).toMatch(/^gameledger-wrapped-2026\.(webm|mp4)$/);
  await download.saveAs(test.info().outputPath(download.suggestedFilename()));
  await button(page, "Close").click();
  await expect(preview).toBeFocused();
  await noErrors(page);
});

test("closing monthly video stops recording and keeps the same paused slide", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 568 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await open(page, { views: true, data: data(d => {
    d.daily[371] = [{ day: "2026-12-04", platform: "steam", id: "900001", name: "Quiet Harbor", minutes: 45 }];
  }) });
  await page.click("[aria-controls=activity]");
  await page.click("#story");
  await page.click(".month-watch");
  expect(await page.locator(".wr-bar").evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0);
  await button(page, "Play slideshow").click();
  await button(page, "Preview video").click();
  await expect(page.locator(".wr-film h2")).toContainText("December 2026");
  await page.getByRole("checkbox", { name: /Include top game/ }).check();
  await button(page, "Create video").click();
  await expect(page.locator(".film-output canvas")).toBeVisible();
  expect(await page.locator(".wr-film").evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0);
  await page.keyboard.press("Escape");
  await expect(page.locator(".wr-film")).toHaveCount(0);
  await page.clock.fastForward(11000);
  await expect(button(page, "Play slideshow")).toBeVisible();
  await expect(page.locator(".wr-slide[data-active]")).toContainText("45m");
  await expect(page.getByRole("link", { name: "Save video" })).toHaveCount(0);
  await noErrors(page);
});

test("an unsupported recorder leaves image saving available", async ({ page }) => {
  await page.addInitScript(() => { window.MediaRecorder = undefined; });
  await share(page);
  await expect(button(page, "Preview video")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await page.click("#story");
  await page.click(".month-watch");
  await expect(page.locator(".wr-month")).toBeVisible();
  await expect(button(page, "Preview video")).toHaveCount(0);
  await noErrors(page);
});

test("missing video formats leave image saving available", async ({ page }) => {
  await page.addInitScript(() => { MediaRecorder.isTypeSupported = () => false; });
  await share(page);
  await expect(button(page, "Preview video")).toHaveCount(0);
  await noErrors(page);
});

for (const mode of ["blocked", "empty", "interrupted", "error"]) {
  test(`capture failure (${mode}) produces no download and preserves the poster`, async ({ page }) => {
    await page.addInitScript(mode => {
      if (mode === "blocked") HTMLCanvasElement.prototype.captureStream = () => { throw new Error("capture unavailable"); };
      else window.MediaRecorder = class {
        static isTypeSupported() { return true; }
        start() {
          if (mode === "interrupted") setTimeout(() => this.onstop(), 100);
          if (mode === "error") setTimeout(() => this.onerror(), 100);
        }
        stop() { this.onstop(); }
      };
    }, mode);
    await share(page);
    await button(page, "Preview video").click();
    await button(page, "Create video").click();
    if (mode === "empty") await page.clock.runFor(8050);
    await expect(page.locator(".wr-film [role=status]")).toContainText("Video unavailable");
    await expect(page.getByRole("link", { name: "Save video" })).toHaveCount(0);
    await page.keyboard.press("Escape");
    await expect(page.getByRole("link", { name: "Save image" })).toHaveAttribute("href", /^blob:/);
    await noErrors(page);
  });
}

test("optional game cards support long names with or without spaces", async ({ page }) => {
  for (const title of ["Moonlight Drift", "Orbit Afterglow", "Interstellarcrossing"]) {
    const fixture = report();
    fixture.wrapped[2026].top_games[0].name = title;
    await open(page, { data: fixture });
    await page.click("#wrapped-open");
    await page.keyboard.press("End");
    await button(page, "Preview video").click();
    await page.getByRole("checkbox", { name: /Include top game/ }).check();
    await expect(page.locator(".film-strip canvas").nth(2)).toHaveAccessibleName("Top game · " + title);
    await page.keyboard.press("Escape");
    await noErrors(page);
  }
});

test("TV controls can include a title, play the preview, pause and reach Save", async ({ page }) => {
  await open(page, { data: report() });
  const press = await tvController(page);
  await page.click("#television");
  await page.click("#wrapped-open");
  await page.keyboard.press("End");
  await button(page, "Preview video").click();
  const opt = page.getByRole("checkbox", { name: /Include top game/ });
  await press(13);
  await expect(opt).toBeFocused();
  await press(0);
  await expect(opt).toBeChecked();
  await page.keyboard.press("ArrowDown");
  await expect(button(page, "Create video")).toBeFocused();
  await press(0);
  await page.clock.resume();
  const play = button(page, "Play video");
  await expect(play).toBeFocused({ timeout: 20000 });
  await page.clock.pauseAt(await page.evaluate(() => Date.now() + 1000));
  await press(0);
  await expect(button(page, "Pause video")).toBeFocused();
  await press(0);
  await expect(play).toBeFocused();
  await press(13);
  await expect(page.getByRole("link", { name: "Save video" })).toBeFocused();
  await press(1);
  await expect(button(page, "Preview video")).toBeFocused();
  await noErrors(page);
});

test("a cancelled play stays quiet and a successful replay clears a device error", async ({ page }) => {
  await page.addInitScript(() => {
    const play = HTMLVideoElement.prototype.play;
    let attempts = 0;
    HTMLVideoElement.prototype.play = function () {
      attempts++;
      if (attempts === 1) return Promise.reject(new DOMException("paused", "AbortError"));
      if (attempts === 2) return Promise.reject(new DOMException("disabled", "NotAllowedError"));
      return play.call(this);
    };
  });
  await share(page);
  await button(page, "Preview video").click();
  await button(page, "Create video").click();
  const save = page.getByRole("link", { name: "Save video" });
  await expect(save).toBeVisible({ timeout: 20000 });
  const status = page.locator(".wr-film [role=status]");
  await button(page, "Play video").click();
  await expect(status).toContainText("Watch before saving");
  await button(page, "Play video").click();
  await expect(status).toContainText("Video unavailable");
  await expect(save).toBeVisible();
  await button(page, "Play video").click();
  await expect(button(page, "Pause video")).toBeVisible();
  await expect(status).toContainText("Watch before saving");
  await noErrors(page);
});
