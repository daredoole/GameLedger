// Look and feel: themes, accent, background, card opacity and custom CSS, saved per Home Assistant user.
import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const KEY = "game_ledger_look";
const SECTION_ORDER = ["kpis", "daily", "achievements", "calendar", "when", "mix", "top", "recent", "friends", "library"];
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
  await expect(dialog(page).locator("label").filter({ hasText: "Opacity" }).locator("output")).toHaveText("60%");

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

test("primary buttons stay legible with a custom accent and after resetting it", async ({ page }) => {
  await open(page, { storage: { glLook: JSON.stringify({ theme: "light" }) } });
  await openLook(page);
  const save = button(page, "Save");
  const accent = dialog(page).getByLabel("Accent colour");
  await expect(save).toHaveCSS("color", "rgb(0, 0, 0)");
  // The stronger text colour switches between these adjacent greys.
  await accent.fill("#757575");
  await expect(save).toHaveCSS("color", "rgb(255, 255, 255)");
  await accent.fill("#767676");
  await expect(save).toHaveCSS("color", "rgb(0, 0, 0)");
  await accent.fill("#101010");
  await expect(save).toHaveCSS("color", "rgb(255, 255, 255)");
  await accent.fill("#eeeeee");
  await expect(save).toHaveCSS("color", "rgb(0, 0, 0)");
  await accent.fill("#000000");
  await expect(save).toHaveCSS("color", "rgb(255, 255, 255)");
  await button(page, "Use theme colour").click();
  await expect(save).toHaveCSS("color", "rgb(0, 0, 0)");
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
  await expect(dialog(page).locator(".bg-picks").first()).toHaveText("No game matches.");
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
  const note = dialog(page).locator(".url-note");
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
  await expect(dialog(page).locator(".bg-picks").first()).toHaveText(/No game artwork yet/);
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
  await open(page, {
    userData: { [KEY]: { theme: "ember", accent: "#ffffff", glass: 50, css: "body{}", off: ["hero"], density: "compact", order: ["library"] } },
  });
  await expect.poll(() => theme(page)).toBe("ember");
  await openLook(page);
  await button(page, "Reset to default").click();
  expect(await theme(page)).toBeNull();
  await expect(dialog(page).getByLabel("Custom CSS")).toHaveValue("");
  await button(page, "Save").click();
  expect(await userData(page)).toEqual({
    v: 1, theme: "midnight", accent: null, bg: "ambient", game: null, img: null, video: null, url: "", blur: 70, show: 55, glass: 100, css: "",
    order: SECTION_ORDER, off: [], chartHeight: 240, density: "comfortable",
  });
  await expect(page.locator("#hero")).toBeVisible();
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

const steamBg = (title, file, animated) => ({
  title,
  appid: 10,
  image: `http://img.test/${file}.jpg`,
  webm: animated ? `http://img.test/${file}.webm` : null,
  mp4: null,
});
const wallpaper = (id) => ({
  id,
  image: `http://img.test/full-${id}.jpg`,
  thumb: `http://img.test/thumb-${id}.jpg`,
  resolution: "3840x2160",
  page: `https://wallhaven.cc/w/${id}`,
});
const withBackgrounds = (extra = {}) =>
  data((d) => {
    d.backgrounds = {
      steam: { equipped: steamBg("Steam Deck", "deck", true), shop: [steamBg("Dusk", "dusk", false)] },
      "wallhaven:Starfall Tactics:1": { items: [wallpaper("aa1"), wallpaper("aa2")], pages: 2 },
      "wallhaven:Starfall Tactics:2": { items: [wallpaper("aa3")], pages: 2 },
      "wallhaven:nothing:1": { items: [], pages: 1 },
      ...extra,
    };
  });
const video = (page) => page.evaluate(() => document.querySelector("#ambient video")?.getAttribute("src") ?? null);

test("Steam backgrounds: the equipped one plays its video, Points Shop ones are stills", async ({ page }) => {
  await open(page, { data: withBackgrounds() });
  await openLook(page);
  await button(page, "Steam").click();
  await expect(dialog(page).locator("h5")).toHaveText(["On your profile", "Points Shop backgrounds for your most played games"]);
  const deck = dialog(page).getByRole("button", { name: "Steam Deck" });
  await expect(deck.locator("em")).toHaveText("Animated");
  await deck.click();
  await expect(deck).toHaveAttribute("aria-pressed", "true");
  expect(await ambient(page)).toMatchObject({ bg: 'url("http://img.test/deck.jpg")', pick: true });
  expect(await video(page)).toBe("http://img.test/deck.webm");
  expect(await page.evaluate(() => document.querySelector("#ambient video").muted)).toBe(true);

  await dialog(page).getByRole("button", { name: "Dusk" }).click();
  expect(await video(page)).toBeNull();
  await deck.click();
  await button(page, "Save").click();
  expect(await userData(page)).toMatchObject({ bg: "steam", img: "http://img.test/deck.jpg", video: "http://img.test/deck.webm" });

  // Reopening asks Steam again and marks the saved choice; one more refresh keeps the same video.
  await openLook(page);
  await expect(dialog(page).getByRole("button", { name: "Steam Deck" })).toHaveAttribute("aria-pressed", "true");
  await button(page, "Cancel").click();
  expect(await video(page)).toBe("http://img.test/deck.webm");

  // Switching kind clears the picture until a new one is chosen.
  await openLook(page);
  await button(page, "A game").click();
  expect(await ambient(page)).toMatchObject({ bg: "", on: false });
  await button(page, "Steam").click();
  await expect(dialog(page).locator(".bg-pick[aria-pressed=true]")).toHaveCount(0);
  await noErrors(page);
});

test("with reduced motion an animated background stays still", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const saved = { bg: "steam", img: "http://img.test/deck.jpg", video: "http://img.test/deck.webm" };
  await open(page, { data: withBackgrounds(), userData: { [KEY]: saved } });
  await expect.poll(async () => (await ambient(page)).bg).toBe('url("http://img.test/deck.jpg")');
  expect(await video(page)).toBeNull();
  await noErrors(page);
});

test("Steam backgrounds: nothing to show, and a failure that can be retried", async ({ page }) => {
  await open(page, { data: withBackgrounds({ steam: { equipped: null, shop: [] } }) });
  await openLook(page);
  await button(page, "Steam").click();
  await expect(dialog(page).getByText(/Nothing from Steam yet/)).toBeVisible();

  await open(page, { data: withBackgrounds({ steam: { equipped: null, shop: [steamBg("Dusk", "dusk", false)] } }) });
  await openLook(page);
  await button(page, "Steam").click();
  await expect(dialog(page).locator("h5")).toHaveText(["Points Shop backgrounds for your most played games"]);

  await open(page, { data: withBackgrounds(), fail: { backgrounds: true } });
  await openLook(page);
  await button(page, "Steam").click();
  await expect(dialog(page).getByText("Could not load Steam backgrounds. Try again later.")).toBeVisible();
  await button(page, "Plain").click();
  await page.evaluate(() => {
    window.__GL__.fail = {};
  });
  await button(page, "Steam").click(); // tried again
  await expect(dialog(page).getByRole("button", { name: "Steam Deck" })).toBeVisible();
  await noErrors(page);
});

test("wallpapers: searched for the game you play, with more pages", async ({ page }) => {
  await open(page, { data: withBackgrounds() });
  await openLook(page);
  await button(page, "Wallpapers").click();
  const search = dialog(page).getByLabel("Search wallpapers");
  await expect(search).toHaveValue("Starfall Tactics");
  const tiles = dialog(page).locator(".bg-pick[data-kind=wallhaven]");
  await expect(tiles).toHaveCount(2);
  await button(page, "More").click();
  await expect(tiles).toHaveCount(3);
  await expect(button(page, "More")).toBeHidden();
  await tiles.nth(2).click();
  expect(await ambient(page)).toMatchObject({ bg: 'url("http://img.test/full-aa3.jpg")', pick: true });
  expect(await video(page)).toBeNull();
  await expect(dialog(page).getByRole("link", { name: "wallhaven.cc" })).toHaveAttribute("rel", "noopener noreferrer");

  await search.fill("nothing");
  await search.press("Enter");
  await expect(dialog(page).getByText("No wallpapers found.")).toBeVisible();
  await search.fill("   ");
  await button(page, "Search").click(); // nothing to search for
  await expect(dialog(page).getByText("No wallpapers found.")).toBeVisible();

  await page.evaluate(() => {
    window.__GL__.fail = { backgrounds: true };
  });
  await search.fill("down");
  await button(page, "Search").click();
  await expect(dialog(page).getByText("Wallpaper search is unavailable right now.")).toBeVisible();
  const calls = await page.evaluate(() => window.calls.filter((m) => m.type === "game_ledger/backgrounds"));
  expect(calls.map((m) => [m.source, m.query, m.page])).toEqual([
    ["wallhaven", "Starfall Tactics", 1],
    ["wallhaven", "Starfall Tactics", 2],
    ["wallhaven", "nothing", 1],
    ["wallhaven", "down", 1],
  ]);
  await noErrors(page);
});

test("wallpapers wait for a search when nothing is playing", async ({ page }) => {
  await open(page, {
    data: withBackgrounds({ "wallhaven:moon:1": { items: [wallpaper("bb1")], pages: 1 } }),
  });
  await page.evaluate(() => {
    delete window.__GL__.data.summary.live; // older answers may leave it out
    window.__GL__.data.summary.last = null;
  });
  await page.clock.runFor(301000); // a reload picks up the change
  await openLook(page);
  await button(page, "Wallpapers").click();
  await expect(dialog(page).getByLabel("Search wallpapers")).toHaveValue("");
  await expect(dialog(page).locator(".bg-pick[data-kind=wallhaven]")).toHaveCount(0);
  await dialog(page).getByLabel("Search wallpapers").fill("moon");
  await button(page, "Search").click();
  await expect(dialog(page).locator(".bg-pick[data-kind=wallhaven]")).toHaveCount(1);
  await expect(button(page, "More")).toBeHidden();
  await noErrors(page);
});

test("look and feel opens before the first load finishes", async ({ page }) => {
  await open(page, { data: withBackgrounds(), mount: false });
  await page.evaluate(() => {
    window.__GL__.delay = { summary: 60000 };
    window.mount();
  });
  await openLook(page);
  await button(page, "Wallpapers").click();
  await expect(dialog(page).getByLabel("Search wallpapers")).toHaveValue("");
  await button(page, "A game").click();
  await expect(dialog(page).locator(".bg-picks").first()).toHaveText(/No game artwork yet/);
  await noErrors(page);
});

// The bars of the daily chart and the calendar cells, as drawn.
const fills = (page) =>
  page.evaluate(() => ({
    bars: [...new Set([...document.querySelectorAll(".seg-fill")].map((p) => p.getAttribute("fill")))],
    heat: [...new Set([...document.querySelectorAll("#heat rect")].map((r) => r.getAttribute("fill")))],
  }));
const LIGHT_BARS = ["#2a78d6", "#0a8a1c", "#6b4ee6", "#d0336f"];
const DARK_BARS = ["#338ced", "#0aac23", "#7b61ff", "#e24d8b"];
const setDarkMode = (page, darkMode) =>
  page.evaluate((d) => {
    window.panel.hass = { ...window.hass, themes: d == null ? {} : { darkMode: d } };
  }, darkMode);

test("the light theme has its own surfaces, inks and chart colours", async ({ page }) => {
  await open(page, { storage: { glLook: JSON.stringify({ theme: "light" }) } });
  expect(await theme(page)).toBe("light");
  expect(await rootVar(page, "--surface")).toBe("#ffffff");
  expect(await rootVar(page, "--text")).toBe("#16181d");
  const { bars, heat } = await fills(page);
  expect(bars.filter((c) => !c.startsWith("url("))).toEqual(expect.arrayContaining(LIGHT_BARS));
  expect(bars.some((c) => DARK_BARS.includes(c))).toBe(false);
  expect(heat).toEqual(expect.arrayContaining(["#e6e9ef", "#2f78d4"]));
  await noErrors(page);
});

test("choosing a theme redraws the charts in its colours, and Cancel puts them back", async ({ page }) => {
  await open(page);
  expect((await fills(page)).bars).toEqual(expect.arrayContaining(DARK_BARS));
  await openLook(page);
  await button(page, "Light").click();
  await expect.poll(async () => (await fills(page)).bars).toEqual(expect.arrayContaining(LIGHT_BARS));
  await expect(dialog(page).getByLabel("Accent colour")).toHaveValue("#2a78d6");
  await button(page, "Cancel").click();
  await expect.poll(async () => (await fills(page)).bars).toEqual(expect.arrayContaining(DARK_BARS));
  expect(await theme(page)).toBeNull();
  await noErrors(page);
});

test("Auto follows Home Assistant's light or dark mode as it changes", async ({ page }) => {
  await open(page, { themes: { darkMode: true }, userData: { [KEY]: { theme: "auto" } } });
  await expect.poll(() => theme(page)).toBeNull(); // dark: Midnight
  await setDarkMode(page, false);
  expect(await theme(page)).toBe("light");
  await expect.poll(async () => (await fills(page)).bars).toEqual(expect.arrayContaining(LIGHT_BARS));
  await setDarkMode(page, false); // the same mode again changes nothing
  expect(await theme(page)).toBe("light");

  await openLook(page);
  await expect(button(page, "Auto")).toHaveAttribute("aria-pressed", "true");
  await expect(dialog(page).getByLabel("Accent colour")).toHaveValue("#2a78d6"); // Light's, while it shows Light
  await button(page, "Midnight").click();
  await button(page, "Save").click();
  await expect(dialog(page)).toBeHidden();
  await setDarkMode(page, true);
  await setDarkMode(page, false);
  expect(await theme(page)).toBeNull(); // a chosen theme stays put
  await noErrors(page);
});

test("Auto follows the system when Home Assistant does not say", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  await open(page, { storage: { glLook: JSON.stringify({ theme: "auto" }) } });
  expect(await theme(page)).toBe("light");
  await setDarkMode(page, null); // themes without darkMode: still the system's
  expect(await theme(page)).toBe("light");
  await page.emulateMedia({ colorScheme: "dark" });
  await setDarkMode(page, true);
  expect(await theme(page)).toBeNull();
  await noErrors(page);
});

const order = (page) =>
  page.evaluate(() =>
    [...document.querySelectorAll("[data-section]")]
      .sort((a, b) => +a.style.order - +b.style.order)
      .map((e) => e.dataset.section),
  );
const section = (page, k) => page.locator(`[data-section="${k}"]`);

test("layout: sections hide, move and go compact, and are saved for the user", async ({ page }) => {
  await open(page);
  expect(await order(page)).toEqual(SECTION_ORDER);
  await openLook(page);
  const look = dialog(page);
  await look.getByRole("checkbox", { name: "Recent achievements" }).uncheck();
  await expect(section(page, "recent")).toBeHidden();
  await look.getByRole("checkbox", { name: "Show what you are playing at the top" }).uncheck();
  await expect(page.locator("#hero")).toBeHidden();
  await look.getByRole("button", { name: "Move Library up" }).click();
  await look.getByRole("button", { name: "Move Totals down" }).click();
  expect(await order(page)).toEqual(["daily", "kpis", "achievements", "calendar", "when", "mix", "top", "recent", "library", "friends"]);
  await expect(look.getByRole("button", { name: "Move Play time up" })).toBeDisabled();
  await expect(look.getByRole("button", { name: "Move Friends down" })).toBeDisabled();

  await button(page, "Compact").click();
  await expect(button(page, "Compact")).toHaveAttribute("aria-pressed", "true");
  expect(await page.evaluate(() => document.documentElement.dataset.density)).toBe("compact");
  expect(await rootVar(page, "--gap")).toBe("10px");

  await button(page, "Save").click();
  await expect(dialog(page)).toBeHidden();
  expect(await userData(page)).toMatchObject({
    order: ["daily", "kpis", "achievements", "calendar", "when", "mix", "top", "recent", "library", "friends"],
    off: ["recent", "hero"],
    density: "compact",
  });

  // Ticking brings a section back.
  await openLook(page);
  await look.getByRole("checkbox", { name: "Recent achievements" }).check();
  await expect(section(page, "recent")).toBeVisible();
  await button(page, "Comfortable").click();
  expect(await page.evaluate(() => document.documentElement.dataset.density ?? null)).toBeNull();
  await noErrors(page);
});

test("moving a section keeps keyboard focus on its arrows", async ({ page }) => {
  await open(page);
  await openLook(page);
  const look = dialog(page);
  const up = look.getByRole("button", { name: "Move Play time up" });
  await up.focus();
  await page.keyboard.press("Enter");
  await expect(look.getByRole("button", { name: "Move Play time down" })).toBeFocused(); // at the top: the other arrow
  await page.keyboard.press("Enter");
  await expect(look.getByRole("button", { name: "Move Play time down" })).toBeFocused();
  expect((await order(page)).slice(0, 2)).toEqual(["kpis", "daily"]);
  const box = look.getByRole("checkbox", { name: "Play time" });
  await box.focus();
  await page.keyboard.press("Space");
  await expect(box).toBeFocused();
  await expect(box).not.toBeChecked();
  await noErrors(page);
});

test("a stored layout is checked: unknown, repeated and missing sections", async ({ page }) => {
  await open(page, {
    userData: { [KEY]: { order: ["library", "nope", "library", 7, "__proto__", "kpis"], off: ["friends", "hero", "x", "friends"], density: "tiny" } },
  });
  await expect.poll(() => order(page)).toEqual(["library", "kpis", "daily", "achievements", "calendar", "when", "mix", "top", "recent", "friends"]);
  await expect(page.locator("#hero")).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.dataset.density ?? null)).toBeNull();
  // A section added since a layout was saved goes after the one it follows by default.
  await open(page, { userData: { [KEY]: { order: ["when", "library"] } } });
  await expect.poll(() => order(page)).toEqual(["kpis", "daily", "achievements", "calendar", "when", "mix", "top", "recent", "friends", "library"]);
  await open(page, { userData: { [KEY]: { order: "kpis", off: "hero" } } });
  await expect.poll(() => order(page)).toEqual(SECTION_ORDER);
  await expect(page.locator("#hero")).toBeVisible();
  await noErrors(page);
});

test("charts redraw at their new width when the layout changes", async ({ page }) => {
  await page.setViewportSize({ width: 1400, height: 900 });
  await open(page);
  const width = () => page.evaluate(() => +document.querySelector("#daily svg").getAttribute("viewBox").split(" ")[2]);
  const half = await width();
  await openLook(page);
  await dialog(page).getByRole("checkbox", { name: "Achievements over time" }).uncheck();
  await expect.poll(width).toBeGreaterThan(half * 1.5); // Play time now has the row to itself
  await noErrors(page);
});
