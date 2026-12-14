import { NOW, calls, data, expect, noErrors, open, test } from "./fixtures.mjs";

const dialog = (page) => page.locator("#modal");

test("most-played row opens the game dialog; close button closes it", async ({ page }) => {
  await open(page);
  const first = page.locator("#top .top-row").first();
  const name = await first.locator(".name").textContent();
  await first.click();
  await expect(dialog(page)).toBeVisible();
  await expect(dialog(page).locator("h2")).toHaveText(name);
  await expect(dialog(page).locator(".m-stats > div")).not.toHaveCount(0);
  await expect(dialog(page).locator("h4").first()).toBeVisible();
  await dialog(page).locator(".m-close").click();
  await expect(dialog(page)).toBeHidden();
  await noErrors(page);
});

test("dialog closes on Escape and on a backdrop click, not on a click inside", async ({ page }) => {
  await open(page);
  await page.locator("#library .tile").first().click();
  await expect(dialog(page)).toBeVisible();
  await dialog(page).locator(".m-body").click();
  await expect(dialog(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog(page)).toBeHidden();
  await page.locator("#library .tile").first().click();
  await expect(dialog(page)).toBeVisible();
  await page.mouse.click(5, 5);
  await expect(dialog(page)).toBeHidden();
});

test("keyboard opens a most-played game with Enter or Space; other keys do nothing", async ({ page }) => {
  await open(page);
  const row = page.locator("#top .top-row").first();
  await row.focus();
  await page.keyboard.press("a");
  await expect(dialog(page)).toBeHidden();
  await page.keyboard.press("Enter");
  await expect(dialog(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await row.focus();
  await page.keyboard.press(" ");
  await expect(dialog(page)).toBeVisible();
});

test("hero and recent achievements open their game", async ({ page }) => {
  await open(page);
  await page.locator("#hero .hero-main").click();
  await expect(dialog(page).locator("h2")).toHaveText("Starfall Tactics");
  await page.keyboard.press("Escape");
  const card = page.locator("#recent .ach").first();
  const game = await card.locator(".g").textContent();
  await card.click();
  await expect(dialog(page).locator("h2")).toHaveText(game);
});

test("a recent achievement whose game is unknown opens nothing", async ({ page }) => {
  await open(page, { data: data((d) => { d.recent[0].game_id = "gone"; }) });
  await page.locator("#recent .ach").first().click();
  await expect(dialog(page)).toBeHidden();
});

test("a game on two platforms switches between them in the dialog", async ({ page }) => {
  const both = data((d) => {
    const steam = d.games.find((g) => g.id === "900002");
    d.games.push({ ...steam, platform: "xbox", id: "NEON", minutes: undefined, cover: [], hero: [], ach_total: 0, ach_unlocked: 0, score_total: 0 });
    d.game["xbox/NEON"] = { game: d.games.at(-1), achievements: [], daily: [], sessions: [] };
  });
  await open(page, { data: both });
  await page.fill("#q", "neon drift");
  await expect(page.locator("#library .tile")).toHaveCount(1);
  await expect(page.locator("#library .tile .badge")).toHaveCount(2);
  await page.locator("#library .tile").click();
  const badges = dialog(page).locator(".m-head .badge");
  await expect(badges).toHaveCount(2);
  await badges.nth(1).click();
  await expect(dialog(page).locator(".m-stats")).toContainText("lifetime on Xbox");
  await expect(dialog(page).locator(".m-stats")).toContainText("no achievements");
  await expect(dialog(page).locator("h4").filter({ hasNotText: /Your notes|On 2 platforms/ })).toHaveCount(0);
  await badges.nth(0).click();
  await expect(dialog(page).locator(".m-stats")).toContainText("lifetime on Steam");
});

test("the dialog still opens when the game details cannot be loaded", async ({ page }) => {
  await open(page, { fail: { game: true } });
  await page.locator("#library .tile").first().click();
  await expect(dialog(page)).toBeVisible();
  await expect(dialog(page).locator(".m-stats")).toBeVisible();
});

test("dialog details: gamerscore, rarity pills, locked and untitled achievements, play-history tooltips", async ({ page }) => {
  const rich = data((d) => {
    const det = d.game["xbox/1A2B3C4D"];
    Object.assign(det.game, { score_total: 1000, score_unlocked: 250, hero: ["http://img.test/hero.png"] });
    det.achievements = [
      { id: "u", name: "Ultra", description: "rare one", unlocked: 1, unlocked_at: det.game.last_played, rarity: 0.4, score: 50, icon_url: "http://img.test/a.png" },
      { id: "r", name: "Rare", unlocked: 1, unlocked_at: det.game.last_played, rarity: 7.5, score: 0, icon_url: "http://img.test/bad.png" },
      { id: "c", name: "", description: "", unlocked: 0, unlocked_at: null, rarity: null },
      { id: "p", name: "Common", unlocked: 1, unlocked_at: null, rarity: 60 },
    ];
  });
  await open(page, { data: rich });
  await page.click('#f-platform button:text-is("Xbox")');
  await page.locator("#library .tile", { hasText: "Velocity Circuit" }).click();
  const dlg = dialog(page);
  await expect(dlg.locator(".m-stats")).toContainText("gamerscore");
  await expect(dlg.locator(".m-stats")).toContainText("250/1,000");
  await expect(dlg.locator(".ach-list .pill.ultra")).toHaveText("Ultra rare 0.4%");
  await expect(dlg.locator(".ach-list .pill.rare")).toHaveText("Rare 7.5%");
  await expect(dlg.locator(".ach-list .ach.locked b")).toHaveText("Achievement");
  await expect(dlg.locator(".ach-list")).toContainText("60% of players");
  await expect(dlg.locator(".ach-list .ph")).toHaveCount(3); // two without icons and a broken one
  await expect(dlg.locator(".m-hero")).toHaveAttribute("style", /hero\.png/);
  const bar = dlg.locator(".chart svg > rect").first();
  await bar.hover();
  await expect(page.locator("#tip")).toHaveClass(/on/);
  await page.mouse.move(2, 2);
  await expect(page.locator("#tip")).not.toHaveClass(/on/);
});

test("dialog play history uses weeks or months for long histories and hides estimates when tracked only", async ({ page }) => {
  const long = data((d) => {
    const det = d.game["steam/900003"];
    det.daily = [
      { day: "2019-01-05", minutes: 120, est: 1 },
      { day: "2019-02-05", minutes: 30, est: 0 },
      ...det.daily,
    ];
    const week = d.game["steam/900004"];
    week.daily = [{ day: "2026-01-10", minutes: 60, est: 1 }, ...week.daily];
  });
  await open(page, { data: long });
  for (const name of ["Hollow Lantern", "Tiny Harbor"]) {
    await page.locator("#library .tile", { hasText: name }).click();
    await expect(dialog(page).locator("h4", { hasText: "Play history" })).toContainText("hatched = estimated");
    await dialog(page).locator(".chart svg > rect").first().hover();
    await expect(page.locator("#tip .tt")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator("#tip")).toBeHidden();
  }
  await page.click('#f-est button:text-is("Tracked only")');
  await page.locator("#library .tile", { hasText: "Hollow Lantern" }).click();
  await expect(dialog(page).locator("h4", { hasText: "Play history" })).toHaveText("Play history");
});

test("the header offers Play and the store page where they exist", async ({ page }) => {
  const d = data((x) => {
    const steam = x.games.find((g) => g.id === "900002");
    x.games.push({ ...steam, platform: "gog", id: "1207658924", name: "Moonlit Archive", minutes: 90 });
    x.game["gog/1207658924"] = { game: x.games.at(-1), achievements: [], daily: [], sessions: [] };
    x.details["gog/1207658924"] = { details: { ...x.details["steam/900001"].details, store_url: "javascript:alert(1)" }, news: null };
  });
  await open(page, { data: d });
  const dlg = dialog(page);
  const play = dlg.locator(".m-actions a.primary");
  const store = dlg.getByRole("link", { name: "Store ↗" });

  await page.locator("#library .tile", { hasText: "Starfall Tactics" }).click();
  await expect(play).toHaveText("▶ Play");
  await expect(play).toHaveAttribute("href", "steam://run/900001");
  await expect(store).toHaveText("Steam Store ↗");
  await expect(store).toHaveAttribute("href", "https://store.steampowered.com/app/900001/");
  await expect(store).toHaveAttribute("target", "_blank");
  await page.keyboard.press("Escape");

  await page.locator("#library .tile", { hasText: "Velocity Circuit" }).click(); // Xbox: no launcher link
  await expect(dlg.locator("h2")).toHaveText("Velocity Circuit");
  await expect(play).toHaveCount(0);
  await expect(store).toBeVisible(); // once the details say where
  await page.keyboard.press("Escape");

  await page.locator("#library .tile", { hasText: "Signal Bay" }).click(); // The catalog has no product slug.
  await expect(dlg.locator(".facts")).toBeVisible();
  await expect(dlg.getByRole("link", { name: "Search Epic Games ↗" })).toHaveAttribute(
    "href", "https://store.epicgames.com/browse?q=Signal%20Bay",
  );
  await page.keyboard.press("Escape");

  await page.fill("#q", "moonlit");
  await page.locator("#library .tile", { hasText: "Moonlit Archive" }).click();
  await expect(play).toHaveText("▶ Open in GOG Galaxy");
  await expect(play).toHaveAttribute("href", "goggalaxy://openGameView/1207658924");
  await expect(dlg.locator(".facts")).toBeVisible();
  await expect(store).toBeHidden(); // an unsafe store address is never linked
  await expect(dlg.getByRole("link", { name: "Search GOG ↗" })).toHaveAttribute(
    "href", "https://www.gog.com/en/games?query=Moonlit%20Archive",
  );
  await noErrors(page);
});

test("achievements by rarity: the rarest you have, what to chase next, filters and rarest first", async ({ page }) => {
  const rated = data((d) => {
    const det = d.game["xbox/1A2B3C4D"];
    const a = (id, unlocked, rarity) => ({ ach_id: id, name: id, unlocked, unlocked_at: unlocked ? det.game.last_played : null, rarity });
    det.achievements = [a("Common", 1, 80), a("Gem", 1, 2.5), a("Unrated", 1, null), a("Easy", 0, 70), a("Easier", 0, 90), a("Mid", 0, 40), a("Hard", 0, 5), a("Mystery", 0, null)];
  });
  await open(page, { data: rated });
  await page.locator("#library .tile", { hasText: "Velocity Circuit" }).click();
  const dlg = dialog(page);
  const hi = dlg.locator(".ach-hi");
  await expect(hi.locator("h5")).toHaveText(["Rarest you have", "Next to chase: most players have these"]);
  await expect(hi.locator("> div").first().locator(".ach b")).toHaveText("Gem");
  await expect(hi.locator(".ach-col .ach b")).toHaveText(["Easier", "Easy", "Mid"]);

  const list = dlg.locator(".ach-list .ach b");
  const filter = (name) => dlg.getByRole("group", { name: "Achievements filter" }).getByRole("button", { name });
  await expect(filter(/^All/)).toHaveText("All (8)");
  await expect(filter(/^All/)).toHaveAttribute("aria-pressed", "true");
  await filter(/^Unlocked/).click();
  await expect(list).toHaveText(["Common", "Gem", "Unrated"]);
  await filter(/^Locked/).click();
  await expect(list).toHaveText(["Easy", "Easier", "Mid", "Hard", "Mystery"]);
  await filter(/^Rare/).click();
  await expect(filter(/^Rare/)).toHaveText("Rare (10% or less) (2)");
  await expect(list).toHaveText(["Gem", "Hard"]);
  await filter(/^All/).click();
  await dlg.getByRole("button", { name: "Rarest first" }).click();
  await expect(dlg.getByRole("button", { name: "Rarest first" })).toHaveAttribute("aria-pressed", "true");
  await expect(list).toHaveText(["Gem", "Hard", "Mid", "Easy", "Common", "Easier", "Unrated", "Mystery"]);
  await dlg.getByRole("button", { name: "Rarest first" }).click();
  await expect(list.first()).toHaveText("Common");
  await noErrors(page);
});

test("without rarity there are no highlights, no rare filter and no sort; an empty filter says so", async ({ page }) => {
  const plain = data((d) => {
    const det = d.game["xbox/1A2B3C4D"];
    det.achievements = det.achievements.slice(0, 3).map((a) => ({ ...a, unlocked: 1, rarity: null }));
  });
  await open(page, { data: plain });
  await page.locator("#library .tile", { hasText: "Velocity Circuit" }).click();
  const dlg = dialog(page);
  await expect(dlg.locator(".ach-list .ach")).toHaveCount(3);
  await expect(dlg.locator(".ach-hi")).toHaveCount(0);
  await expect(dlg.getByRole("button", { name: "Rarest first" })).toHaveCount(0);
  const group = dlg.getByRole("group", { name: "Achievements filter" });
  await expect(group.getByRole("button")).toHaveText(["All (3)", "Unlocked (3)", "Locked (0)"]);
  await group.getByRole("button", { name: /^Locked/ }).click();
  await expect(dlg.locator(".ach-list + p")).toHaveText("None.");
  await noErrors(page);
});

// A day key n days before the fixture's now, in the browser's time zone.
const day = (n) => new Date(NOW - n * 864e5).toLocaleDateString("en-CA", { timeZone: "America/New_York" });
const played = (days, est = false) => days.map((n) => ({ day: day(n), minutes: 30, est, platform: "xbox", id: "1A2B3C4D", name: "Velocity Circuit" }));
const sessionTiles = (page) => dialog(page).locator(".m-sessions > div");

test("sessions and streaks: counts, average, longest and day runs", async ({ page }) => {
  const d = data((x) => {
    const det = x.game["xbox/1A2B3C4D"];
    const start = Math.floor(NOW / 1000) - 5 * 86400;
    det.session_stats = { count: 4, seconds: 4 * 3600, longest: { start, end: start + 2.5 * 3600 } };
    // A four-day run long ago, and a three-day run up to yesterday (still going); a single estimated day today.
    det.daily = [...played([40, 39, 38, 37, 3, 2, 1]), ...played([0], true)];
  });
  await open(page, { data: d });
  await page.locator("#library .tile", { hasText: "Velocity Circuit" }).click();
  await expect(dialog(page).locator("h4", { hasText: "Sessions and streaks" })).toBeVisible();
  await expect(sessionTiles(page)).toHaveText([
    "4sessions tracked", "1h 0maverage session", /^2h 30mlongest, \w{3} \d+, \d{4}$/, "4 dayslongest streak", "3 dayscurrent streak",
  ]);
  // Estimates never extend the streak, regardless of the chart filter.
  await page.keyboard.press("Escape");
  await page.click('#f-est button:text-is("Tracked only")');
  await page.locator("#library .tile", { hasText: "Velocity Circuit" }).click();
  await expect(sessionTiles(page).nth(4)).toHaveText("3 dayscurrent streak");
  await noErrors(page);
});

test("one session, a broken run and no streaks to speak of", async ({ page }) => {
  const d = data((x) => {
    const det = x.game["xbox/1A2B3C4D"];
    const start = Math.floor(NOW / 1000) - 86400;
    det.session_stats = { count: 1, seconds: 1800, longest: { start, end: start + 1800 } };
    det.daily = played([10, 9, 5]); // a two-day run that ended long ago
  });
  await open(page, { data: d });
  await page.locator("#library .tile", { hasText: "Velocity Circuit" }).click();
  await expect(sessionTiles(page)).toHaveText(["1session tracked", "30maverage session", /^30mlongest/, "2 dayslongest streak"]);
  await page.keyboard.press("Escape");

  const none = data((x) => {
    const det = x.game["xbox/1A2B3C4D"];
    det.session_stats = { count: 0, seconds: 0, longest: null };
    det.daily = played([10]);
  });
  await open(page, { data: none });
  await page.locator("#library .tile", { hasText: "Velocity Circuit" }).click();
  await expect(dialog(page).locator(".m-stats")).toBeVisible();
  await expect(dialog(page).locator("h4", { hasText: "Sessions and streaks" })).toHaveCount(0);
  await noErrors(page);
});

test("a game on several platforms shows the split and switches from it by keyboard", async ({ page }) => {
  const three = data((d) => {
    const steam = d.games.find((g) => g.id === "900002"); // 3,423 min, 22/30
    const extra = [
      { ...steam, platform: "xbox", id: "NEONX", minutes: 1141, ach_total: 0, ach_unlocked: 0, score_total: 0 },
      { ...steam, platform: "psn", id: "NEONP", minutes: 0, ach_total: 10, ach_unlocked: undefined, score_total: 0 },
    ];
    d.games.push(...extra);
    for (const g of extra) d.game[`${g.platform}/${g.id}`] = { game: g, achievements: [], daily: [], sessions: [], friends: [] };
  });
  await open(page, { data: three });
  await page.fill("#q", "neon drift");
  await page.locator("#library .tile").click();
  const split = dialog(page).locator(".split");
  await expect(split.locator("summary")).toHaveText("On 3 platforms · 76 h in all");
  await split.locator("summary").click();
  await expect(split.locator(".split-bar")).toHaveAttribute("aria-label", "Steam 57 h, Xbox 19 h, PlayStation 0 h");
  await expect(split.locator(".split-bar > div")).toHaveCount(2); // nothing drawn for no time
  const items = split.locator(".split-item");
  await expect(items).toHaveText(["Steam57 h (75%) · 22/30 achievements", "Xbox19 h (25%)", "PlayStation0 h (0%) · 0/10 trophies"]);
  await expect(dialog(page).locator(".m-head .steam")).toHaveAttribute("aria-pressed", "true");

  await dialog(page).locator(".m-head .xbox").focus();
  await page.keyboard.press("Enter");
  await expect(dialog(page).locator(".m-stats")).toContainText("lifetime on Xbox");
  await expect(dialog(page).locator(".m-head .xbox")).toHaveAttribute("aria-pressed", "true");
  await expect(dialog(page).locator(".m-head .xbox")).toBeFocused();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(dialog(page).locator(".m-stats")).toContainText("lifetime on PlayStation");
  await noErrors(page);
});

test("a game on several platforms never played has no split bar", async ({ page }) => {
  const both = data((d) => {
    const steam = d.games.find((g) => g.id === "900002");
    steam.minutes = 0;
    d.games.push({ ...steam, platform: "gog", id: "1207658930", ach_total: 0 });
    d.game["gog/1207658930"] = { game: d.games.at(-1), achievements: [], daily: [], sessions: [], friends: [] };
  });
  await open(page, { data: both });
  await page.fill("#q", "neon drift");
  await page.locator("#library .tile").click();
  await expect(dialog(page).locator(".split summary")).toHaveText("On 2 platforms · 0 h in all");
  await expect(dialog(page).locator(".split-bar")).toHaveCount(0);
  await expect(dialog(page).locator(".split-item").nth(1)).toHaveText("GOG0 h");
});

test("every tracked store is available from the hero, library and filtered search", async ({ page }) => {
  const copies = data((d) => {
    const base = d.games.find((g) => g.id === "900001");
    for (const [platform, id, url] of [
      ["psn", "PPSA99887", "https://store.playstation.com/concept/99009900"],
      ["xbox", "XB1", "https://www.xbox.com/games/store/x/9EXAMPLE9999"],
      ["epic", "Example", "https://store.epicgames.com/p/starfall-tactics"],
      ["nintendo", "SW1", null],
    ]) {
      const game = { ...base, platform, id, minutes: 5 };
      d.games.push(game);
      d.game[platform + "/" + id] = { game, achievements: [], daily: [], sessions: [] };
      d.details[platform + "/" + id] = {
        details: { ...d.details["steam/900001"].details, store_url: url },
      };
    }
  });
  await open(page, { data: copies });
  const links = dialog(page).locator(".store-link");
  const checkStores = async () => {
    await expect(links).toHaveCount(5);
    for (const [name, href] of [
      ["Steam Store", "https://store.steampowered.com/app/900001/"],
      ["PlayStation Store", "https://store.playstation.com/concept/99009900"],
      ["Xbox Store", "https://www.xbox.com/games/store/x/9EXAMPLE9999"],
      ["Epic Games Store", "https://store.epicgames.com/p/starfall-tactics"],
      ["Search Nintendo", "https://www.nintendo.com/us/search/#q=Starfall%20Tactics"],
    ]) {
      const link = links.filter({ hasText: name });
      await expect(link).toHaveAttribute("href", href);
      await expect(link).toHaveAttribute("target", "_blank");
      await expect(link).toHaveAttribute("rel", "noopener noreferrer");
    }
  };
  await page.getByRole("button", { name: "View game" }).click();
  await checkStores();
  await page.keyboard.press("Escape");
  await page.locator("#library .tile", { hasText: "Starfall Tactics" }).click();
  await checkStores();
  const psn = dialog(page).locator(".m-head .psn");
  await psn.press("Enter");
  await expect(psn).toBeFocused();
  await expect(psn).toHaveAttribute("aria-pressed", "true");
  await expect(dialog(page).locator(".m-stats")).toContainText("lifetime on PlayStation");
  await checkStores();
  expect((await calls(page, "details")).filter((call) => call.platform === "psn")).toHaveLength(2);
  await page.keyboard.press("Escape");
  await page.click('#f-platform button:text-is("Xbox")');
  await page.fill("#q", "starfall");
  await page.locator("#library .tile").click();
  await checkStores();
  await noErrors(page);
});

test("a missing, foreign or malformed product URL keeps the store search", async ({ page }) => {
  const games = data((d) => {
    const name = "Moon & Sun: #1 + 2?";
    d.games.find((g) => g.id === "1A2B3C4D").name = name;
    d.game["xbox/1A2B3C4D"].game.name = name;
    d.details["xbox/1A2B3C4D"].details.store_url = "https://www.xbox.com.example.org/games/store/x/999";
    d.details["epic/Lighthouse"].details.store_url = "https://store.epicgames.com/p/../redirect";
  });
  await open(page, { data: games });
  await page.locator("#library .tile", { hasText: "Moon & Sun" }).click();
  const store = dialog(page).locator(".store-link");
  await expect(dialog(page).locator(".facts")).toBeVisible();
  await expect(store).toHaveAttribute("href", "https://www.xbox.com/search/results?q=Moon%20%26%20Sun%3A%20%231%20%2B%202%3F");
  await page.keyboard.press("Escape");
  await page.locator("#library .tile", { hasText: "Signal Bay" }).click();
  await expect(dialog(page).locator(".facts")).toBeVisible();
  await expect(store).toHaveAttribute("href", "https://store.epicgames.com/browse?q=Signal%20Bay");
  await page.keyboard.press("Escape");
  await page.locator("#library .tile", { hasText: "Tidebreaker" }).click();
  await expect(store).toHaveAttribute("href", "https://store.playstation.com/search/Tidebreaker");
  await noErrors(page);
});

test("a slow platform switch cannot replace a more recent selection or reopen a closed game", async ({ page }) => {
  const copies = data((d) => {
    const other = { ...d.games.find((g) => g.id === "900001"), platform: "xbox", id: "STARX", minutes: 2 };
    d.games.push(other);
    d.game["xbox/STARX"] = { game: other, achievements: [], daily: [], sessions: [] };
  });
  await open(page, { data: copies });
  await page.locator("#library .tile", { hasText: "Starfall Tactics" }).click();
  const xbox = dialog(page).locator(".m-head .xbox");
  await page.evaluate(() => { window.__GL__.delay.game = 2000; });
  await xbox.click();
  await page.evaluate(() => { window.__GL__.delay.game = 0; });
  const steam = dialog(page).locator(".m-head .steam");
  await steam.click();
  await expect(steam).toBeFocused();
  await page.clock.runFor(2500);
  await expect(dialog(page).locator(".m-stats")).toContainText("lifetime on Steam");
  await page.evaluate(() => { window.__GL__.delay.game = 2000; });
  await xbox.click();
  await page.keyboard.press("Escape");
  await page.clock.runFor(2500);
  await expect(dialog(page)).toBeHidden();
  await noErrors(page);
});

test("fictional catalog IDs open searches and never launch an installed game", async ({ page }) => {
  const samples = data((d) => {
    d.game["steam/900001"].game.sample = true;
    d.game["steam/900001"].game.cover = ["http://img.test/poster.png"];
  });
  await open(page, { data: samples });
  await page.getByRole("button", { name: "View game" }).click();
  await expect(dialog(page).locator(".m-actions a")).toHaveCount(1);
  await expect(dialog(page).locator(".store-link")).toHaveAttribute("href", "https://store.steampowered.com/search/?term=Starfall%20Tactics");
  await noErrors(page);
});
