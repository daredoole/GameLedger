// Look and feel: themes, accent, background, card opacity and custom CSS, saved per Home Assistant user.
import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const KEY = "game_ledger_look";
const dialog = (page) => page.locator("#settings");
const openLook = async (page) => {
  await page.getByRole("button", { name: "Look and feel" }).click();
  await expect(dialog(page)).toBeVisible();
};
const button = (page, name) => dialog(page).getByRole("button", { name, exact: true });
const rootVar = (page, name) =>
  page.evaluate((n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim(), name);
const theme = (page) => page.evaluate(() => document.documentElement.dataset.theme ?? null);
const ambient = (page) =>
  page.evaluate(() => {
    const a = document.querySelector("#ambient");
    return { bg: a.style.backgroundImage, on: a.classList.contains("on"), pick: a.classList.contains("pick") };
  });
const userData = (page) => page.evaluate((k) => window.userData[k] ?? null, KEY);

// Wide artwork for three games; the live game (Starfall Tactics) is one of them.
const withArt = () =>
  data((d) => {
    const art = { "steam/900001": "live", "xbox/1A2B3C4D": "velocity" };
    for (const g of d.games) {
      const k = `${g.platform}/${g.id}`;
      if (art[k]) g.hero = [`http://img.test/${art[k]}.jpg`];
    }
  });

test("themes, accent and card opacity preview live and are saved for the user", async ({ page }) => {
  await open(page);
  expect(await theme(page)).toBeNull();
  await openLook(page);
  await expect(button(page, "Midnight")).toHaveAttribute("aria-pressed", "true");

  await button(page, "Synthwave").click();
  expect(await theme(page)).toBe("synthwave");
  expect(await rootVar(page, "--surface")).toBe("#170f24");
  await expect(dialog(page).getByLabel("Accent colour")).toHaveValue("#ff5fd2");
  await expect(button(page, "Use theme colour")).toBeDisabled();

  await dialog(page).getByLabel("Accent colour").fill("#12ab34");
  expect(await rootVar(page, "--accent")).toBe("#12ab34");
  await expect(button(page, "Use theme colour")).toBeEnabled();
  await button(page, "Use theme colour").click();
  expect(await rootVar(page, "--accent")).toBe("#ff5fd2");
  await dialog(page).getByLabel("Accent colour").fill("#12AB34");

  await dialog(page).getByLabel("Opacity").fill("60");
  expect(await rootVar(page, "--glass")).toBe("0.6");
  await expect(dialog(page).locator("output").last()).toHaveText("60%");

  await button(page, "Save").click();
  await expect(dialog(page)).toBeHidden();
  const saved = await userData(page);
  expect(saved).toMatchObject({ theme: "synthwave", accent: "#12ab34", glass: 60, bg: "ambient" });
  expect(JSON.parse(await page.evaluate(() => localStorage.glLook))).toEqual(saved);
  await noErrors(page);

  // Another device: Home Assistant's copy wins over what this browser had.
  await open(page, { userData: { [KEY]: saved }, storage: { glLook: JSON.stringify({ theme: "forest" }) } });
  await expect.poll(() => theme(page)).toBe("synthwave");
  expect(await rootVar(page, "--accent")).toBe("#12ab34");
  await noErrors(page);
});

test("Cancel, Escape and the close button undo the preview", async ({ page }) => {
  await open(page);
  for (const leave of [
    () => button(page, "Cancel").click(),
    () => page.keyboard.press("Escape"),
    () => button(page, "Close").click(),
  ]) {
    await openLook(page);
    await button(page, "Ember").click();
    expect(await theme(page)).toBe("ember");
    await leave();
    await expect(dialog(page)).toBeHidden();
    await expect.poll(() => theme(page)).toBeNull(); // the close event follows the dialog hiding
  }
  expect(await userData(page)).toBeNull();
  await noErrors(page);
});

test("backgrounds: a game's artwork, an image link, plain, and back to now playing", async ({ page }) => {
  await open(page, { data: withArt() });
  expect(await ambient(page)).toMatchObject({ bg: 'url("http://img.test/live.jpg")', on: true, pick: false });
  await openLook(page);
  await button(page, "Now playing").click(); // already chosen: nothing changes
  await expect(button(page, "Now playing")).toHaveAttribute("aria-pressed", "true");
  await expect(dialog(page).getByLabel("Blur")).toHaveValue("70");

  await button(page, "A game").click();
  const picks = dialog(page).locator(".bg-pick");
  await expect(picks).toHaveCount(2);
  await expect(picks.first()).toHaveAccessibleName("Velocity Circuit"); // most played first
  await expect(dialog(page).getByLabel("Blur")).toHaveValue("8");
  await expect(dialog(page).getByLabel("Strength")).toHaveValue("80");
  await dialog(page).getByLabel("Find a game").fill("zzz");
  await expect(dialog(page).locator(".bg-picks")).toHaveText("No game matches.");
  await dialog(page).getByLabel("Find a game").fill("star");
  await expect(picks).toHaveCount(1);
  await picks.first().click();
  await expect(picks.first()).toHaveAttribute("aria-pressed", "true");
  expect(await ambient(page)).toMatchObject({ bg: 'url("http://img.test/live.jpg")', on: true, pick: true });
  await dialog(page).getByLabel("Blur").fill("20");
  expect(await rootVar(page, "--bg-blur")).toBe("20px");
  await dialog(page).getByLabel("Strength").fill("35");
  expect(await rootVar(page, "--bg-show")).toBe("0.35");

  await button(page, "Plain").click();
  expect(await ambient(page)).toMatchObject({ bg: "", on: false });
  await expect(dialog(page).getByLabel("Blur")).toBeHidden();

  await button(page, "Image link").click();
  const url = dialog(page).getByLabel("Image link");
  const note = dialog(page).locator(".look-note").first();
  await expect(note).toHaveText("Your browser loads the image straight from that address.");
  for (const bad of ["ftp://img.test/w.jpg", "//img.test/w.jpg", "data:image/png;base64,AAAA", "x".repeat(2100)]) {
    await url.fill(bad);
    await expect(note).toHaveClass(/\berr\b/);
    expect((await ambient(page)).on).toBe(false);
  }
  await url.fill("/local/wall.jpg");
  await expect(note).not.toHaveClass(/\berr\b/);
  expect(await ambient(page)).toMatchObject({ bg: 'url("http://ledger.test/local/wall.jpg")', on: true, pick: true });
  await url.fill('https://img.test/a b".jpg');
  expect((await ambient(page)).bg).toBe('url("https://img.test/a%20b%22.jpg")');
  await button(page, "Save").click();

  // The chosen image stays while the live game changes.
  await page.clock.runFor(61000);
  expect((await ambient(page)).bg).toBe('url("https://img.test/a%20b%22.jpg")');

  // Back to now playing: the live game's art returns.
  await openLook(page);
  await expect(url).toHaveValue('https://img.test/a b".jpg');
  await button(page, "Now playing").click();
  expect(await ambient(page)).toMatchObject({ bg: 'url("http://img.test/live.jpg")', on: true, pick: false });
  await button(page, "Save").click();
  await noErrors(page);
});

test("a saved game background shows at once, and plain stays plain", async ({ page }) => {
  const game = { theme: "slate", bg: "game", game: "xbox/1A2B3C4D", img: "http://img.test/velocity.jpg" };
  await open(page, { data: withArt(), storage: { glLook: JSON.stringify(game) }, userData: { [KEY]: null } });
  expect(await theme(page)).toBe("slate");
  expect(await ambient(page)).toMatchObject({ bg: 'url("http://img.test/velocity.jpg")', pick: true });

  await open(page, { data: withArt(), userData: { [KEY]: { bg: "none" } } });
  await expect.poll(async () => (await ambient(page)).on).toBe(false);
  await page.clock.runFor(61000); // a live refresh leaves it plain
  expect(await ambient(page)).toMatchObject({ bg: "", on: false });

  await open(page, { userData: { [KEY]: { bg: "none" } } }); // no artwork at all
  await expect.poll(async () => (await ambient(page)).on).toBe(false);
  await openLook(page);
  await button(page, "A game").click();
  await expect(dialog(page).locator(".bg-picks")).toHaveText(/No game artwork yet/);
  await noErrors(page);
});

test("custom CSS styles only this page, never runs script, and ?safe opens without it", async ({ page }) => {
  await open(page);
  await openLook(page);
  const css = dialog(page).getByLabel("Custom CSS");
  await css.fill(".top h1 { letter-spacing: 7px }");
  expect(await page.evaluate(() => getComputedStyle(document.querySelector(".top h1")).letterSpacing)).toBe("7px");
  await css.fill(".top h1 { letter-spacing: 7px } </style><script>window.pwned = 1</script><img src=x onerror=window.pwned=2>");
  expect(await page.evaluate(() => window.pwned)).toBeUndefined();
  expect(await page.locator("#gl-custom").evaluate((e) => e.childElementCount)).toBe(0);
  await expect(page.locator("img[src=x]")).toHaveCount(0);
  await button(page, "Save").click();
  const saved = await userData(page);
  expect(saved.css).toContain("letter-spacing");

  await open(page, { userData: { [KEY]: saved }, query: "?safe" });
  await expect.poll(() => page.evaluate(() => document.querySelector("#gl-custom").textContent)).toBe("");
  await openLook(page);
  await expect(dialog(page).getByLabel("Custom CSS")).toHaveValue(saved.css);
  await noErrors(page);
});

test("reset returns to the default look", async ({ page }) => {
  await open(page, { userData: { [KEY]: { theme: "ember", accent: "#ffffff", glass: 50, css: "body{}" } } });
  await expect.poll(() => theme(page)).toBe("ember");
  await openLook(page);
  await button(page, "Reset to default").click();
  expect(await theme(page)).toBeNull();
  await expect(dialog(page).getByLabel("Custom CSS")).toHaveValue("");
  await button(page, "Save").click();
  expect(await userData(page)).toEqual({
    v: 1, theme: "midnight", accent: null, bg: "ambient", game: null, img: null, url: "", blur: 70, show: 55, glass: 100, css: "",
  });
  await noErrors(page);
});

test("when Home Assistant cannot store it, the look is kept on this device and says so", async ({ page }) => {
  await open(page, { fail: { set_user_data: true, get_user_data: true } });
  await openLook(page);
  await button(page, "Forest").click();
  await button(page, "Save").click();
  await expect(dialog(page).locator(".look-foot").getByRole("status")).toHaveText(/Saved on this device only/);
  await expect(dialog(page)).toBeVisible();
  await button(page, "Close").click();
  await expect(dialog(page)).toBeHidden();
  await page.evaluate(() => new Promise((r) => setTimeout(r, 0)));
  expect(await theme(page)).toBe("forest");
  expect(JSON.parse(await page.evaluate(() => localStorage.glLook)).theme).toBe("forest");
  await noErrors(page);
});

test("stored settings are checked before use", async ({ page }) => {
  await open(page, { storage: { glLook: "{not json" } });
  expect(await theme(page)).toBeNull();

  const junk = {
    theme: "toString", accent: "red", bg: "video", game: "x".repeat(301), img: "javascript:alert(1)",
    url: 7, blur: "x", show: 500, glass: null, css: 9,
  };
  await open(page, { userData: { [KEY]: junk } });
  await expect.poll(() => rootVar(page, "--bg-show")).toBe("1");
  expect(await theme(page)).toBeNull();
  expect(await rootVar(page, "--accent")).toBe("#6aabf1");
  expect(await rootVar(page, "--bg-blur")).toBe("70px");
  expect(await rootVar(page, "--glass")).toBe("1");
  expect(await ambient(page)).toMatchObject({ pick: false });

  await open(page, { userData: { [KEY]: { bg: "game", game: 5, img: 5, blur: "", show: -4 } } });
  await expect.poll(() => rootVar(page, "--bg-show")).toBe("0");
  expect(await rootVar(page, "--bg-blur")).toBe("8px");
  expect(await ambient(page)).toMatchObject({ bg: "", on: false });
  await noErrors(page);
});
