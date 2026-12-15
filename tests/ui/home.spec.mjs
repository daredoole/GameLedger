import { data, expect, noErrors, open, test } from "./fixtures.mjs";

test("recently played scrolls, opens games, friends and recent unlocks", async ({ page }) => {
  await open(page);
  const first = page.locator(".home-game").first();
  await expect(first).toContainText("Velocity Circuit");
  await page.locator("#rail-next").click();
  await expect(page.locator("#rail-back")).toBeEnabled();
  await page.locator("#rail-back").click();
  await expect(first).toBeInViewport();
  for (const selector of [".home-game", ".home-friend", ".home-unlock", ".pick-game"]) {
    await page.locator(selector).first().click();
    await expect(page.locator("#modal")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator("#modal")).toBeHidden();
  }
  await noErrors(page);
});

test("suggestions use median length, mood, genre, history and saved status", async ({ page }) => {
  const fixture = data((d) => {
    const [a, b, c, e, f, g] = d.games;
    d.recent[0].name = null;
    a.ach_unlocked = a.ach_total - 1;
    a.hero = ["http://img.test/hero"];
    delete a.cover;
    b.status = "backlog";
    b.genres = ["Racing", "Strategy"];
    c.status = "playing";
    c.ach_total = 10;
    c.ach_unlocked = 8;
    e.status = "dropped";
    f.status = "wishlist";
    g.status = "beaten";
    Object.assign(d.games[6], {minutes: 0, last_played: 0, ach_unlocked: 0});
    d.sessions[371] = [20, 40, 120, 10].map((n,i) => ({
      platform: i===3 ? b.platform : a.platform, game_id: i===3 ? b.id : a.id,
      start: d.generated_at-100000*(i+1), end: d.generated_at-100000*(i+1)+60*n,
    }));
  });
  await open(page, { data: fixture });
  const results = page.locator("#pick-results");
  await expect(page.locator(".home-unlock").first()).toContainText("Achievement");
  await page.selectOption("#pick-mood", "new");
  await expect(results).toContainText("In your backlog");
  await page.selectOption("#pick-mood", "");
  await expect(page.locator("#continue")).not.toContainText("Ember Keep");
  await page.selectOption("#pick-genre", "Racing");
  await expect(results).toContainText("In your backlog");
  await page.selectOption("#pick-time", "30");
  await expect(results).not.toContainText("Velocity Circuit");
  await expect(results).toContainText("Typical session · 10m");
  await page.selectOption("#pick-time", "60");
  await expect(results).toContainText("Typical session · 40m");
  await page.selectOption("#pick-mood", "finish");
  await expect(results).toContainText("1 achievement left");
  await page.selectOption("#pick-genre", "");
  await expect(results).not.toContainText("No session history");
  await page.check("#unknown");
  await expect(results).toContainText("No session history");
  await page.selectOption("#pick-mood", "familiar");
  await expect(results).toContainText("No session history");
  await page.selectOption("#pick-mood", "new");
  await page.selectOption("#pick-time", "0");
  await expect(results).toContainText("Never played");
  await page.selectOption("#pick-genre", "Strategy");
  await page.selectOption("#pick-mood", "finish");
  await expect(results).toContainText("No matches");
  await page.locator('#f-platform [data-v="steam"]').click();
  await expect(page.locator("#pick-genre")).toHaveValue("Strategy");
  await noErrors(page);
});

test("Home fits a phone with no genre, recent games or friends", async ({page}) => {
  await page.setViewportSize({width:360,height:780});
  await open(page, {data: data(d => {
    d.games.forEach(g => {g.last_played=0;g.genres=[];});
    d.friends=[];d.recent=[{platform:"pc",game_id:"missing"}];
  })});
  await expect(page.locator("#continue-row")).toBeHidden();
  await expect(page.locator("#pick-genre")).toBeHidden();
  await expect(page.locator(".pick-game").first()).toBeVisible();
  expect(await page.evaluate(()=>document.body.scrollWidth)).toBeLessThanOrEqual(360);
  await noErrors(page);
});

test("hiding the hero hides Gaming Home and preserves the library", async ({page}) => {
  await open(page, {storage:{glLook:JSON.stringify({off:["hero"]})}});
  await expect(page.locator("#home")).toBeHidden();
  await expect(page.locator("#library")).toBeVisible();
});

test("time-of-day picks use local session starts, recent medians and the platform filter", async ({ page }) => {
  const fixture = data(d => {
    const other = { ...d.games.find(g => g.id === "900001"), platform: "xbox", id: "SECOND", minutes: 90000 };
    d.games.push(other);
    d.game["xbox/SECOND"] = { game: other, achievements: [], daily: [], sessions: [] };
    const session = (hour, minutes, day = "2026-12-07") => {
      const start = Date.parse(day + "T" + hour + ":00:00-05:00") / 1000;
      return { platform: "steam", game_id: "900001", name: "Starfall Tactics", start, end: start + minutes * 60 };
    };
    d.sessions[371] = [session("18", 115, "2026-09-01"), session("05", 15), session("12", 90),
      session("17", 20), session("21", 40), session("22", 100), session("04", 90, "2026-12-08")];
  });
  await open(page, { views: true, data: fixture });
  const habits = page.locator("#habits"), picks = page.locator("#pick-results");
  await expect(habits).toContainText("6 sessions");
  await expect(habits.locator("strong")).toHaveText(["1", "1", "2", "2"]);
  const evening = habits.getByRole("button", { name: /Evening/ });
  await evening.press("Enter");
  await expect(evening).toHaveAttribute("aria-pressed", "true");
  await expect(habits).toContainText("Typical session · 30m");
  await expect(picks.locator(".pick-game")).toHaveCount(1);
  await expect(picks).toContainText("Steam · Evening · 2 sessions");
  await picks.locator(".pick-game").click();
  await expect(page.locator(".m-head .steam")).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.press("Escape");
  await expect(picks).toContainText("Typical session · 30m");
  await page.selectOption("#pick-time", "15");
  await expect(page.locator("#unknown-option")).toBeHidden();
  await picks.getByRole("button", { name: "Try 30 min" }).click();
  await expect(picks).toContainText("Starfall Tactics");
  await habits.getByRole("button", { name: /Morning/ }).click();
  await expect(picks).toContainText("Typical session · 15m");
  await expect(evening).toHaveAttribute("aria-pressed", "false");
  await habits.getByRole("button", { name: /Morning/ }).click();
  await expect(page.locator("#unknown-option")).toBeVisible();
  await page.selectOption("#platform-choice", "xbox");
  await expect(habits).toBeEmpty();
  await noErrors(page);
});
