// Friends, friend comparison, game details, screenshots, news and the sponsor menu.
import { calls, data, expect, noErrors, open, test, tvController } from "./fixtures.mjs";

const dialog = (page) => page.locator("#modal");
const shot = (page) => page.locator("#shot");
const card = (page, name) => page.locator("#friends .friend", { hasText: name });
const tile = (page, name) => page.locator("#library .tile", { hasText: name });
const NOVA = "76500000000000001";

function friendRow(id, name, extra = {}) {
  return {
    platform: "steam", id, name, avatar: null, online: false, status: "Offline", game_id: null, game_name: null,
    last_seen: null, since: null, score: null, private: false, synced: 1, owned: 0, minutes: null, shared: 0,
    latest: null, ...extra,
  };
}

// ---- dashboard friends section ----------------------------------------------------------

test("friends section lists status, games in common and play time", async ({ page }) => {
  await open(page);
  await expect(page.locator("#friends-sub")).toHaveText("7 friends · 4 online · 3 in game");
  await expect(page.locator("#friends .friend b")).toHaveText(["Comet", "Nova", "QuietStorm", "Pixel", "Lumen", "Rook", "Moth"]);
  await expect(card(page, "Comet")).toContainText("Playing Tidebreaker");
  await expect(card(page, "Comet")).toContainText("PlayStation");
  await expect(card(page, "Comet")).toContainText("2 in common");
  await expect(card(page, "Nova")).toContainText("Playing Starfall Tactics");
  await expect(card(page, "Nova")).toContainText("2 in common");
  await expect(card(page, "Nova").locator(".st")).toHaveClass(/play/);
  await expect(card(page, "Pixel").locator(".st")).toHaveClass(/ on/);
  await expect(card(page, "QuietStorm")).toContainText("31,870 G");
  await expect(card(page, "Lumen")).toContainText("Last online 1 d ago");
  await expect(card(page, "Moth")).toContainText("Library private");
  await expect(page.locator("#fmore")).toBeHidden();

  await page.click('#f-platform button:text-is("Xbox")');
  await expect(page.locator("#friends-sub")).toHaveText("2 friends · 1 online · 1 in game");
  await page.click('#f-platform button:text-is("Epic")');
  await expect(page.locator("#friends-card")).toBeHidden();
  await page.click('#f-platform button:text-is("All")');

  await page.fill("#fq", "no");
  await expect(page.locator("#friends .friend b")).toHaveText(["Nova"]);
  await page.fill("#fq", "zzz");
  await expect(page.locator("#friends .empty")).toHaveText("No friends match your search.");
  await noErrors(page);
});

test("friend cards: singular count, initials, broken avatars, plain online and offline", async ({ page }) => {
  const d = data((x) => {
    x.friends = [
      friendRow("1", "ada", { online: true, status: null }),
      friendRow("2", "Bo", { avatar: "http://img.test/bad.png" }),
    ];
  });
  await open(page, { data: d });
  await expect(page.locator("#friends-sub")).toHaveText("2 friends · 1 online");
  await expect(card(page, "ada")).toContainText("Online");
  await expect(card(page, "ada").locator(".ini")).toHaveText("A");
  await expect(card(page, "Bo")).toContainText("Offline");
  await card(page, "Bo").scrollIntoViewIfNeeded();
  await expect(card(page, "Bo").locator(".ini")).toHaveText("B"); // the image failed to load
  await page.click('#f-platform button:text-is("Steam")');
  await page.fill("#fq", "bo");
  await expect(page.locator("#friends-sub")).toHaveText("2 friends · 1 online");

  await page.evaluate(() => {});
  const one = data((x) => (x.friends = [friendRow("1", "Solo")]));
  await open(page, { data: one });
  await expect(page.locator("#friends-sub")).toHaveText("1 friend · 0 online");
});

test("long friend lists show twelve, then all", async ({ page }) => {
  const d = data((x) => {
    x.friends = Array.from({ length: 15 }, (_, i) => friendRow(String(i + 1), `Friend ${i + 1}`));
  });
  await open(page, { data: d });
  await expect(page.locator("#friends .friend")).toHaveCount(12);
  await page.click("#fmore");
  await expect(page.locator("#friends .friend")).toHaveCount(15);
  await expect(page.locator("#fmore")).toBeHidden();
});

test("no friends, or an older backend without them, hides the section", async ({ page }) => {
  await open(page, { fail: { friends: true } });
  await expect(page.locator("#friends-card")).toBeHidden();
  await open(page, { data: data((x) => (x.friends = [])) });
  await expect(page.locator("#friends-card")).toBeHidden();
  await noErrors(page);
});

// ---- friend view --------------------------------------------------------------------------

test("a Steam friend compares play time and lists games you don't own", async ({ page }) => {
  await open(page);
  await card(page, "Nova").click();
  const dlg = dialog(page);
  await expect(dlg.locator("h2")).toHaveText("Nova");
  await expect(dlg.locator(".hero-meta .live")).toHaveText("Playing Starfall Tactics");
  await expect(dlg.locator(".m-stats")).toContainText("2games in common");
  await expect(dlg.locator(".m-stats")).toContainText("their play time");
  await expect(dlg.locator(".m-stats")).toContainText("your play time");
  await expect(dlg.locator(".m-stats")).toContainText("friends since");
  await expect(dlg.locator(".cmp .legend")).toContainText("YouNovaplay time");
  await expect(dlg.locator(".cmp-row")).toHaveCount(2);
  await expect(dlg.locator(".cmp .more button")).toBeHidden();
  await dlg.locator(".cmp-bars").first().hover();
  await expect(page.locator("#tip .tt")).toHaveText("Starfall Tactics");
  await page.mouse.move(0, 0);
  const link = dlg.locator(".theirs a", { hasText: "Moonlit Forge" });
  await expect(link).toHaveAttribute("href", "https://store.steampowered.com/app/900010/");
  await expect(link).toHaveAttribute("target", "_blank");
  await expect(link).toHaveAttribute("rel", "noopener noreferrer");
  await expect(link.locator(".lp")).toHaveText(/h$/);
  expect(await calls(page, "friend")).toEqual([{ type: "game_ledger/friend", platform: "steam", friend_id: NOVA }]);

  await dlg.locator(".cmp-row", { hasText: "Neon Drift" }).focus();
  await page.keyboard.press("Enter");
  await expect(dlg.locator("h2")).toHaveText("Neon Drift");
  await card(page, "Nova").click({ force: true }).catch(() => {});
  await page.keyboard.press("Escape");
  await card(page, "Nova").click();
  await dlg.locator(".cmp-row", { hasText: "Starfall" }).focus();
  await page.keyboard.press("a"); // other keys do nothing
  await expect(dlg.locator("h2")).toHaveText("Nova");
  await dlg.locator(".cmp-row", { hasText: "Starfall" }).click();
  await expect(dlg.locator("h2")).toHaveText("Starfall Tactics");
  await noErrors(page);
});

test("an Xbox friend compares achievements and gamerscore", async ({ page }) => {
  await open(page);
  await card(page, "QuietStorm").click();
  const dlg = dialog(page);
  await expect(dlg.locator(".m-stats")).toContainText("31,870 Gtheir gamerscore");
  await expect(dlg.locator(".m-stats")).toContainText("23,450 Gyour gamerscore");
  await expect(dlg.locator(".m-stats")).toContainText("games they played");
  await expect(dlg.locator(".cmp .legend")).toContainText("achievements unlocked");
  await expect(dlg.locator(".cmp-row").first()).toContainText("ach.");
  await expect(dlg.locator(".theirs > div", { hasText: "Sky Rally" })).toContainText("4 d ago");
  await expect(dlg.locator(".theirs a")).toHaveCount(0);
});

test("private, unsynced, empty and missing friend details", async ({ page }) => {
  await open(page);
  await card(page, "Moth").click();
  await expect(dialog(page)).toContainText("Moth keeps their game library private");
  await expect(dialog(page).locator(".m-stats")).toContainText("Private");
  await page.keyboard.press("Escape");

  const d = data((x) => {
    const f = x.friend[`steam/${NOVA}`];
    f.friend.synced = null;
    f.friend.since = null;
    f.shared = [];
    f.theirs = [];
    f.totals = { owned: 0, minutes: null, score: null };
    const q = x.friend["xbox/2533000000000001"];
    q.friend.score = null;
    q.shared = [];
    q.theirs = [{ id: "1", name: "Unplayed", cover: [], them: { minutes: null, last_played: null } }];
    x.summary.profiles.xbox = null;
    const r = x.friend["steam/76500000000000003"];
    r.shared = [];
    r.theirs = [];
  });
  await open(page, { data: d });
  await card(page, "Nova").click();
  await expect(dialog(page)).toContainText("Nova's library syncs within the next hour.");
  await expect(dialog(page).locator(".m-stats")).toContainText("—their play time");
  await expect(dialog(page).locator(".m-stats")).not.toContainText("friends since");
  await page.keyboard.press("Escape");
  await card(page, "QuietStorm").click();
  await expect(dialog(page).locator(".m-stats")).toContainText("—their gamerscore");
  await expect(dialog(page).locator(".m-stats")).toContainText("—your gamerscore");
  await expect(dialog(page).locator(".theirs .lp")).toHaveText("");
  await page.keyboard.press("Escape");
  await card(page, "Rook").click();
  await expect(dialog(page)).toContainText("No games in common yet.");
  await page.keyboard.press("Escape");

  await open(page, { fail: { friend: true } });
  await card(page, "Nova").click();
  await expect(dialog(page).locator(".err")).toHaveText("Could not load this friend. Try again after the next sync.");
  await dialog(page).getByRole("button", { name: "Close" }).click();
  await expect(dialog(page)).not.toBeVisible();
});

test("long comparisons show twelve games, then all; unknown games stay put", async ({ page }) => {
  const d = data((x) => {
    const f = x.friend[`steam/${NOVA}`];
    f.shared = Array.from({ length: 14 }, (_, i) => ({
      id: i ? "900001" : "missing",
      name: `Game ${i}`,
      cover: [],
      me: { minutes: i * 10 },
      them: { minutes: null },
    }));
  });
  await open(page, { data: d });
  await card(page, "Nova").click();
  const dlg = dialog(page);
  await expect(dlg.locator(".cmp-row")).toHaveCount(12);
  await dlg.locator(".cmp .more button").click();
  await expect(dlg.locator(".cmp-row")).toHaveCount(14);
  await dlg.locator(".cmp-row", { hasText: "Game 0" }).click();
  await expect(dlg.locator("h2")).toHaveText("Nova");
});

// ---- game details ---------------------------------------------------------------------------

test("game details: facts, genres, links, screenshots and news", async ({ page }) => {
  await open(page);
  await tile(page, "Starfall Tactics").click();
  const dlg = dialog(page);
  const facts = dlg.locator(".facts");
  await expect(facts).toContainText("Released Mar 4, 2024");
  await expect(facts).toContainText("Developer Lantern Works");
  await expect(facts).toContainText("Publisher Northlight Games");
  await expect(facts.locator("a .score")).toHaveText("86");
  await expect(dlg.locator(".chip")).toHaveText(["Strategy", "Indie"]);
  await expect(dlg.locator(".links a")).toHaveText(["Official website ↗"]);
  await expect(dlg.locator(".links a").first()).toHaveAttribute("rel", "noopener noreferrer");
  await expect(dlg.locator(".shot")).toHaveCount(4);
  const news = dlg.locator(".news-item");
  await expect(news).toHaveCount(3);
  await expect(news.first().locator(".pill.patch")).toHaveText("Patch notes");
  await expect(news.first().locator("a")).toHaveAttribute("href", "https://example.com/news/0");
  await dlg.locator(".news + .more button").click();
  await expect(news).toHaveCount(4);
  await expect(news.last().locator(".nm")).toHaveText("");
  await expect(dlg.locator(".news + .more button")).toBeHidden();
  expect(await calls(page, "details")).toEqual([{ type: "game_ledger/details", platform: "steam", game_id: "900001" }]);
  await noErrors(page);
});

test("screenshot viewer: next, previous, keys, close button, backdrop and Escape", async ({ page }) => {
  await open(page);
  await tile(page, "Starfall Tactics").click();
  await dialog(page).locator(".shot").nth(1).click();
  const count = shot(page).locator(".count");
  await expect(count).toHaveText("2 / 4");
  await expect(shot(page).locator("img")).toHaveAttribute("alt", "Screenshot 2 of 4");
  await shot(page).getByRole("button", { name: "Next screenshot" }).click();
  await expect(count).toHaveText("3 / 4");
  await shot(page).getByRole("button", { name: "Previous screenshot" }).click();
  await shot(page).getByRole("button", { name: "Previous screenshot" }).click();
  await shot(page).getByRole("button", { name: "Previous screenshot" }).click();
  await expect(count).toHaveText("4 / 4");
  await page.keyboard.press("ArrowRight");
  await expect(count).toHaveText("1 / 4");
  await page.keyboard.press("ArrowLeft");
  await expect(count).toHaveText("4 / 4");
  await page.keyboard.press("x");
  await expect(count).toHaveText("4 / 4");
  await shot(page).locator(".count").click(); // inside the picture: stays open
  await expect(shot(page)).toBeVisible();
  await shot(page).getByRole("button", { name: "Close screenshot" }).click();
  await expect(shot(page)).not.toBeVisible();
  await expect(dialog(page)).toBeVisible();

  await dialog(page).locator(".shot").first().click();
  await page.mouse.click(5, 5); // the backdrop
  await expect(shot(page)).not.toBeVisible();
  await dialog(page).locator(".shot").first().click();
  await page.keyboard.press("Escape");
  await expect(shot(page)).not.toBeVisible();
  await expect(dialog(page)).toBeVisible();

  const one = data((x) => {
    const det = x.details["steam/900001"].details;
    det.screenshots = det.screenshots.slice(0, 1);
  });
  await open(page, { data: one });
  await tile(page, "Starfall Tactics").click();
  await dialog(page).locator(".shot").click();
  await expect(shot(page).locator(".nav")).toHaveCount(0);
});

test("game details from Xbox and Epic, and games with none", async ({ page }) => {
  await open(page);
  await tile(page, "Velocity Circuit").click();
  const dlg = dialog(page);
  await expect(dlg.locator(".facts > span")).toHaveText(["Released Oct 12, 2023", "Developer Apex Forge"]);
  await expect(dlg.locator(".links a")).toHaveCount(0);
  await expect(dlg.getByRole("link", { name: "Store ↗" })).toHaveAttribute("href", "https://www.xbox.com/games/store/x/9ABCDEF12345");
  await expect(dlg.locator(".shot")).toHaveCount(0);
  await expect(dlg.locator(".news-item")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await tile(page, "Signal Bay").click();
  await expect(dlg.locator(".facts > span")).toHaveText(["Released Coming soon"]);
  await expect(dlg.locator(".desc")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await tile(page, "Neon Drift").click();
  await expect(dlg.locator("h4", { hasText: "About" })).toHaveCount(0);
  await expect(dlg.getByText("Loading game info…")).toHaveCount(0);
});

test("scores, unsafe links, empty details and the store background", async ({ page }) => {
  const d = data((x) => {
    const det = x.details["steam/900001"].details;
    det.score = 60;
    det.score_url = "javascript:alert(1)";
    det.website = "http://example.com/plain";
    det.background = "http://img.test/bg.png";
    x.details["steam/900001"].news = [{ id: "1", title: "Bad link", url: "javascript:alert(1)", excerpt: "", patch: false, date: null }];
    x.details["xbox/1A2B3C4D"].details.score = 40;
    x.details["epic/Lighthouse"].details.coming_soon = false;
    x.game["xbox/1A2B3C4D"].game.hero = ["http://img.test/hero.png"];
    x.details["xbox/1A2B3C4D"].details.background = "http://img.test/other.png";
  });
  await open(page, { data: d });
  await tile(page, "Starfall Tactics").click();
  const dlg = dialog(page);
  await expect(dlg.locator(".score")).toHaveClass("score mid");
  await expect(dlg.locator(".facts a")).toHaveCount(0);
  await expect(dlg.locator(".links a")).toHaveCount(0); // a plain-http website is not linked
  await expect(dlg.locator(".news-item a")).toHaveCount(0);
  await expect(dlg.locator(".news-item b")).toHaveText("Bad link");
  await expect(dlg.locator(".news-item p")).toHaveCount(0);
  await expect(dlg.locator(".m-hero")).toHaveAttribute("style", /img\.test\/bg\.png/);
  await page.keyboard.press("Escape");
  await tile(page, "Velocity Circuit").click();
  await expect(dlg.locator(".score")).toHaveClass("score low");
  await expect(dlg.locator(".m-hero")).toHaveAttribute("style", /hero\.png/);
  await page.keyboard.press("Escape");
  await tile(page, "Signal Bay").click();
  await expect(dlg.locator("h4", { hasText: "About" })).toHaveCount(0);
  await noErrors(page);
});

test("a failed or late details answer never lands in the wrong view", async ({ page }) => {
  await open(page, { fail: { details: true } });
  await tile(page, "Starfall Tactics").click();
  await expect(dialog(page).getByText("Loading game info…")).toHaveCount(0);
  await expect(dialog(page).locator(".facts")).toHaveCount(0);

  // Keep the first response pending until the replacement dialog is visible,
  // even when the test machine takes over a second to run the clicks.
  for (const fail of [false, true]) {
    await open(page, { delay: { details: 1000 }, fail: { details: fail } });
    await page.clock.pauseAt(await page.evaluate(() => Date.now() + 1000));
    await tile(page, "Starfall Tactics").click();
    await expect(dialog(page).getByText("Loading game info…")).toBeVisible();
    await page.keyboard.press("Escape");
    await card(page, "Nova").click();
    await expect(dialog(page).locator("h2")).toHaveText("Nova");
    await page.clock.runFor(1500);
    await expect(dialog(page).locator("h2")).toHaveText("Nova");
    await expect(dialog(page).locator(".facts")).toHaveCount(0);
  }
  await noErrors(page);
});

// ---- friends who play and achievement comparison ------------------------------------------------

test("friends who play a game, and comparing achievements with one", async ({ page }) => {
  await open(page);
  await tile(page, "Starfall Tactics").click();
  const dlg = dialog(page);
  const rows = dlg.locator(".who-row");
  await expect(dlg.locator("h4", { hasText: "Friends who play" })).toHaveText("Friends who play (2)");
  await expect(rows.first()).toContainText("Playing now · 137 h");
  await expect(rows.nth(1)).toContainText("Played 3 d ago · 11 h");
  await rows.first().getByRole("button", { name: "Compare achievements with Nova" }).click();
  await expect(dlg.locator("h4", { hasText: "Achievements:" })).toHaveText("Achievements: you and Nova");
  const seg = dlg.locator('[aria-label="Compare filter"] button');
  await expect(seg).toHaveCount(4);
  await expect(seg.first()).toHaveAttribute("aria-pressed", "true");
  await expect(dlg.locator(".cmpl").first()).toContainText("You");
  const total = await dlg.locator(".ach-list .ach").count();
  for (const name of ["Both", "Only you", "Only Nova"]) {
    await seg.filter({ hasText: name }).click();
    await expect(seg.filter({ hasText: name })).toHaveAttribute("aria-pressed", "true");
    expect(await dlg.locator(".ach-list .ach").count()).toBeLessThan(total);
  }
  await expect(dlg.locator(".ach.them").first()).toContainText("✓ Nova ·");
  await dlg.getByRole("button", { name: "Stop comparing" }).click();
  await expect(dlg.locator("h4", { hasText: "Achievements (" })).toBeVisible();

  await rows.nth(1).getByRole("button", { name: "Compare" }).click();
  await expect(dlg).toContainText("Rook keeps their achievements for this game private.");
  expect((await calls(page, "unlocks")).at(-1)).toEqual({
    type: "game_ledger/unlocks", platform: "steam", game_id: "900001", friend_id: "76500000000000003",
  });
  await noErrors(page);
});

test("comparison edge cases: failures, nothing in a filter, unknown unlock times", async ({ page }) => {
  await open(page, { fail: { unlocks: true } });
  await tile(page, "Starfall Tactics").click();
  await dialog(page).locator(".who-row").first().getByRole("button", { name: /Compare/ }).click();
  await expect(dialog(page)).toContainText("Could not load Nova's achievements. Try again later.");

  const d = data((x) => {
    const ids = x.game["xbox/1A2B3C4D"].achievements.map((a) => a.ach_id);
    x.unlocks["xbox/1A2B3C4D/2533000000000001"] = { unlocks: Object.fromEntries(ids.map((id) => [id, 1])) };
  });
  await open(page, { data: d });
  await tile(page, "Velocity Circuit").click();
  const dlg = dialog(page);
  await expect(dlg.locator(".who-row").first()).toContainText("41/50 achievements");
  await dlg.locator(".who-row").first().getByRole("button", { name: /Compare/ }).click();
  await expect(dlg.locator(".ach.them").first().locator(".cmpl span").last()).toHaveText("✓ QuietStorm");
  await dlg.locator('[aria-label="Compare filter"] button', { hasText: "Only you" }).click();
  await expect(dlg.getByText("None.")).toBeVisible();
});

test("who-plays rows without play data, and games where comparing is not offered", async ({ page }) => {
  const friendsOf = (rows) => rows.map((r) => ({ avatar: null, online: false, playing: false, minutes: null, last_played: null, ach_unlocked: null, ach_total: null, score_unlocked: null, ...r }));
  const d = data((x) => {
    x.game["xbox/2B3C4D5E"].friends = friendsOf([{ id: "1", name: "Owner" }, { id: "2", name: "Partial", ach_unlocked: 3 }]);
    x.game["epic/Lighthouse"].friends = friendsOf([{ id: "3", name: "EpicPal", minutes: 60 }]);
    x.game["steam/900002"].achievements = [];
    x.game["steam/900002"].friends = friendsOf([{ id: "4", name: "NoAch", minutes: 30 }]);
    delete x.game["steam/900003"].friends;
  });
  await open(page, { data: d });
  await tile(page, "Ember Keep").click();
  const dlg = dialog(page);
  await expect(dlg.locator(".who-row").first()).toHaveText("OOwnerNot played yetCompare");
  await expect(dlg.locator(".who-row").nth(1)).toContainText("Not played yet · 3 achievements");
  await page.keyboard.press("Escape");
  await tile(page, "Signal Bay").click();
  await expect(dlg.locator(".who-row button")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await tile(page, "Neon Drift").click();
  await expect(dlg.locator(".who-row button")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await tile(page, "Hollow Lantern").click();
  await expect(dlg.locator(".who-row")).toHaveCount(0);
  await noErrors(page);
});

// ---- sponsor menu ------------------------------------------------------------------------------

test("sponsor menu opens, links out safely and closes on Escape or outside clicks", async ({ page }) => {
  await open(page);
  const menu = page.locator(".sponsor-menu");
  await expect(menu).toBeHidden();
  await page.click("#sponsor summary");
  await expect(menu).toBeVisible();
  const links = menu.locator("a");
  await expect(links.locator("b")).toHaveText(["GitHub Sponsors", "Buy Me a Coffee", "Star on GitHub"]);
  for (const link of await links.all()) {
    await expect(link).toHaveAttribute("target", "_blank");
    await expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(await link.getAttribute("href")).toMatch(/^https:\/\//);
  }
  await menu.locator("p").click(); // inside: stays open
  await expect(menu).toBeVisible();
  await page.click("h1");
  await expect(menu).toBeHidden();
  await page.click("h1"); // closed already: nothing to do
  await page.click("#sponsor summary");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Escape");
  await expect(menu).toBeHidden();
  await expect(page.locator("#sponsor summary")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(menu).toBeVisible();
  await page.keyboard.press("a");
  await expect(menu).toBeVisible();
  await noErrors(page);
});

test("two quick clicks on a slow friend open one view", async ({ page }) => {
  await open(page);
  // Long enough that Nova's answer cannot land between the two clicks, however slow the machine.
  await page.evaluate(() => { window.__GL__.delay.friend = 5000; });
  await card(page, "Nova").click();
  await card(page, "Pixel").click();
  await page.clock.runFor(6000);
  await expect(dialog(page).locator("h2")).toHaveText("Pixel");
  await noErrors(page);
});

test("TV mode browses screenshots without losing the nested viewer", async ({page})=>{
  await open(page);
  const press=await tvController(page);
  await page.click("#television");
  await tile(page,"Starfall Tactics").click();
  await dialog(page).locator(".shot").first().click();
  const count=shot(page).locator(".count");
  const next=shot(page).getByRole("button",{name:"Next screenshot"});
  await expect(count).toHaveText("1 / 4");
  await press(14);
  await expect(count).toHaveText("4 / 4",{timeout:1500});
  await press(15);
  await expect(count).toHaveText("1 / 4");
  await next.focus();
  await page.keyboard.press("ArrowRight");
  await expect(count).toHaveText("2 / 4");
  await expect(next).toBeFocused();
  await press(0);
  await expect(count).toHaveText("3 / 4");
  await expect(next).toBeFocused();
  await press(1);
  await expect(shot(page)).toBeHidden();
  await expect(dialog(page)).toBeVisible();
  await press(1);
  await expect(dialog(page)).toBeHidden();
  await noErrors(page);
});
