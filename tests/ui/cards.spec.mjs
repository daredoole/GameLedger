// Dashboard cards: now playing, play time per day and the gamer card, in a stand-in dashboard.
import { NOW, data, expect, keepCoverage, test } from "./fixtures.mjs";

const NOW_PLAYING = "game-ledger-now-playing-card";
const WEEK = "game-ledger-week-card";
const GAMER = "game-ledger-gamer-card";
const ONE = [{ entry_id: "e1", name: "GameLedger", picture: null, user_id: null }];

/** Demo data as the server sends it: the summary always lists the players. */
const demo = (edit) =>
  data((d) => {
    Object.assign(d.summary, { players: ONE, player: "e1" });
    if (edit) edit(d);
  });

async function openCards(page, opts = {}) {
  await keepCoverage(page);
  await page.clock.install({ time: opts.now ?? NOW });
  await page.addInitScript((c) => {
    window.__GL__ = c;
  }, { data: opts.data ?? demo(), fail: opts.fail ?? {}, delay: opts.delay ?? {}, predefine: opts.predefine, lang: opts.lang, hass: opts.hass });
  await page.goto("http://ledger.test/tests/ui/cards.html");
  await expect(page.locator("body[data-ready]")).toBeAttached();
}
const mount = (page, tag, config = {}) =>
  page.evaluate(([t, c]) => void window.mountCard(t, c), [tag, config]);
const noErrors = async (page) => expect(await page.evaluate(() => window.errors)).toEqual([]);

test("the cards are offered in the card picker with a visual editor", async ({ page }) => {
  await openCards(page);
  const info = await page.evaluate(async () => {
    const cards = window.customCards.map((c) => c.type);
    const form = customElements.get("game-ledger-week-card").getConfigForm();
    const base = customElements.get("game-ledger-gamer-card").getConfigForm();
    return {
      cards,
      stubs: cards.map((t) => customElements.get(t).getStubConfig()),
      week: form.schema.map((s) => s.name),
      labels: form.schema.map((s) => form.computeLabel(s)),
      base: base.schema.map((s) => s.name),
      sizes: cards.map((t) => document.createElement(t).getCardSize()),
    };
  });
  expect(info.cards).toEqual([NOW_PLAYING, WEEK, GAMER]);
  expect(info.stubs).toEqual([{}, { days: 7 }, {}]);
  expect(info.week).toEqual(["title", "entry_id", "days"]);
  expect(info.labels).toEqual(["Title", "Player (leave empty for the first)", "Days"]);
  expect(info.base).toEqual(["title", "entry_id"]);
  expect(info.sizes).toEqual([3, 3, 4]);
  await noErrors(page);
  // Another copy already defined a card: it is kept, the rest are added, other cards stay listed.
  await openCards(page, { predefine: true });
  expect(await page.evaluate(() => window.customCards.map((c) => c.type))).toEqual([
    "someone-elses-card",
    NOW_PLAYING,
    WEEK,
  ]);
  await noErrors(page);
});

test("bad settings are refused with a message the editor shows", async ({ page }) => {
  await openCards(page);
  const errors = await page.evaluate(() =>
    [
      ["game-ledger-gamer-card", null],
      ["game-ledger-gamer-card", { entry_id: "" }],
      ["game-ledger-gamer-card", { entry_id: 5 }],
      ["game-ledger-week-card", { days: 3 }],
      ["game-ledger-week-card", null],
    ].map(([tag, config]) => {
      try {
        document.createElement(tag).setConfig(config);
        return "accepted";
      } catch (e) {
        return e.message;
      }
    }),
  );
  expect(errors).toEqual([
    "Invalid configuration",
    "entry_id must be a GameLedger player",
    "entry_id must be a GameLedger player",
    "days must be 7, 14 or 30",
    "Invalid configuration",
  ]);
});

test("now playing: the live game, how long, and today's time left", async ({ page }) => {
  await openCards(page, {
    data: demo((d) => {
      d.games.find((g) => g.id === "900001").cover = ["javascript:alert(1)", "http://img.test/starfall.png"];
    }),
  });
  await mount(page, NOW_PLAYING, { title: "Gaming", entry_id: "e1" });
  const card = page.locator(NOW_PLAYING);
  await expect(card.locator(".title")).toHaveText("Gaming");
  await expect(card.locator(".game")).toHaveText("Starfall Tactics");
  await expect(card.locator(".status")).toHaveText("Playing on Steam · 40 min");
  await expect(card.locator(".cover img")).toHaveCount(0); // http is not allowed; javascript: never
  await expect(card.locator(".cover span")).toHaveText("S");
  await expect(card.locator(".meter-text")).toHaveText("2 h 6 min left todayof 8 h");
  await expect(card.locator('[role="progressbar"]')).toHaveAttribute("aria-valuenow", "354");
  const sent = await page.evaluate(() => window.calls.map((c) => c.entry_id));
  expect(sent).toEqual(["e1", "e1"]);
  await noErrors(page);
});

test("now playing: covers load from https or Home Assistant, and a broken one falls back", async ({ page }) => {
  await openCards(page, {
    data: demo((d) => {
      d.games.find((g) => g.id === "900001").hero = ["/custom_components/game_ledger/brand/icon.png"];
    }),
  });
  await mount(page, NOW_PLAYING);
  await expect(page.locator(`${NOW_PLAYING} .cover img`)).toHaveAttribute(
    "src",
    "/custom_components/game_ledger/brand/icon.png",
  );
  await openCards(page, {
    data: demo((d) => {
      d.games.find((g) => g.id === "900001").cover = ["https://img.test/bad.png"];
    }),
  });
  await mount(page, NOW_PLAYING);
  await expect(page.locator(`${NOW_PLAYING} .cover span`)).toHaveText("S");
  await expect(page.locator(`${NOW_PLAYING} .cover img`)).toHaveCount(0);
  await noErrors(page);
});

for (const [secondsAgo, text] of [
  [30, "just now"],
  [600, "10 min ago"],
  [3 * 3600, "3 h ago"],
  [3 * 86400, "3 days ago"],
]) {
  test(`now playing: last played ${text}`, async ({ page }) => {
    await openCards(page, {
      data: demo((d) => {
        d.summary.live = [];
        d.summary.last = { platform: "xbox", game_id: "unknown", name: null, last_played: d.summary.now - secondsAgo };
        d.summary.screen_time = { ...d.summary.screen_time, limit: 0, remaining: null };
      }),
    });
    await mount(page, NOW_PLAYING);
    const card = page.locator(NOW_PLAYING);
    await expect(card.locator(".status")).toHaveText(`Last played on Xbox · ${text}`);
    await expect(card.locator(".game")).toHaveText("Unknown game");
    await expect(card.locator(".cover span")).toHaveText("?");
    await expect(card.locator(".meter")).toHaveCount(0);
  });
}

test("now playing: nothing yet, and over the limit", async ({ page }) => {
  await openCards(page, {
    data: demo((d) => {
      d.summary.live = [];
      d.summary.last = null;
    }),
  });
  await mount(page, NOW_PLAYING);
  await expect(page.locator(NOW_PLAYING).locator(".empty")).toHaveText("Nothing played yet.");

  await openCards(page, {
    data: demo((d) => {
      d.summary.screen_time = { ...d.summary.screen_time, today: 500, remaining: 0, over_limit: true };
    }),
  });
  await mount(page, NOW_PLAYING);
  const meter = page.locator(`${NOW_PLAYING} .meter`);
  await expect(meter).toHaveClass(/over/);
  await expect(meter.locator(".meter-text")).toHaveText("Daily limit reachedof 8 h");
  await expect(meter.locator(".fill")).toHaveAttribute("style", "width:100.0%");
});

test("a player that is not set up, or any other failure, says so", async ({ page }) => {
  await openCards(page, { fail: { summary: { code: "not_loaded", message: "x" } } });
  await mount(page, GAMER, { entry_id: "gone" });
  await expect(page.locator(GAMER).locator(".empty")).toHaveText("GameLedger isn't set up for this player.");
  await openCards(page, { fail: { daily: null } });
  await mount(page, WEEK);
  await expect(page.locator(WEEK).locator(".empty")).toHaveText("Couldn't load GameLedger.");
});

test("cards refresh every minute while shown, and stop when removed", async ({ page }) => {
  await openCards(page);
  await mount(page, GAMER);
  await expect(page.locator(`${GAMER} .stat`).first()).toBeVisible();
  const count = () => page.evaluate(() => window.calls.length);
  expect(await count()).toBe(2);
  await page.clock.runFor(60000);
  await expect.poll(count).toBe(4);
  await page.evaluate(() => document.querySelector("game-ledger-gamer-card").remove());
  await page.clock.runFor(120000);
  expect(await count()).toBe(4);
  // Setting hass again (every state change) does not reload; only the timer or new settings do.
  await page.evaluate(() => {
    const el = document.createElement("game-ledger-gamer-card");
    el.hass = window.hass; // not configured yet: nothing happens
    document.body.append(el);
    el.setConfig({});
    el.hass = window.hass;
  });
  await expect.poll(count).toBe(6);
});

test("new settings reload, and a slower earlier answer never replaces a newer one", async ({ page }) => {
  await openCards(page, { delay: { summary: 500 } });
  await mount(page, NOW_PLAYING, { title: "Old" });
  await page.evaluate(() => document.querySelector("game-ledger-now-playing-card").setConfig({ title: "New" }));
  await page.clock.runFor(1000);
  await expect(page.locator(`${NOW_PLAYING} .title`)).toHaveText("New");
  await expect(page.locator(`${NOW_PLAYING} ha-card`)).toHaveCount(1);
});

test("play time per day: stacked by platform, with totals, comparison and hover details", async ({ page }) => {
  await openCards(page);
  await mount(page, WEEK, { days: 7 });
  const card = page.locator(WEEK);
  await expect(card.locator(".big")).toHaveText(/^28 h \d+ min$/);
  await expect(card.locator(".head")).toContainText("this week");
  await expect(card.locator(".delta")).toHaveText(/^▲ 2 h \d+ min vs the period before$/);
  await expect(card.locator(".axis")).toHaveCount(7);
  await expect(card.locator(".axis").last()).toHaveText("Wed");
  await expect(card.locator(".legend span")).toHaveText(["Steam", "Xbox", "PlayStation", "Epic Games"]);
  await expect(card.locator("path")).toHaveCount(18);
  expect(await page.evaluate(() => window.calls.find((c) => c.type === "game_ledger/daily").days)).toBe(14);

  const bars = card.locator("rect.hit");
  await expect(bars).toHaveCount(7);
  await expect(bars.last()).toHaveAttribute("aria-label", /^Wed, Dec 9: 5 h 5\d min \(Steam 2 h 3\d min, Xbox 1 h 5\d min, Epic Games 1 h 1\d min\)$/);
  await bars.last().hover();
  const tip = card.locator(".tip");
  await expect(tip).toBeVisible();
  await expect(tip.locator("b")).toHaveText(/^Wed, Dec 9 · 5 h/);
  await expect(tip.locator("div")).toHaveCount(3);
  await expect(tip).toHaveClass("tip left"); // the right half opens to the left of the bar
  await page.mouse.move(0, 0);
  await expect(tip).toBeHidden();
  await bars.first().focus();
  await expect(tip).toBeVisible();
  await expect(tip).toHaveClass("tip");
  await bars.first().blur();
  await expect(tip).toBeHidden();
  await expect(card.locator("table caption")).toHaveText("Play time per day, this week");
  await expect(card.locator("table tr")).toHaveCount(7);
  await noErrors(page);
});

test("play time per day: 14 and 30 days label fewer days; empty days have no bar", async ({ page }) => {
  await openCards(page);
  await mount(page, WEEK, { days: "14" });
  await mount(page, WEEK, { days: 30 });
  const [two, month] = [page.locator(WEEK).first(), page.locator(WEEK).last()];
  await expect(two.locator(".head")).toContainText("last 14 days");
  await expect(two.locator(".axis")).toHaveCount(8); // every other day and today
  await expect(month.locator(".axis")).toHaveCount(7); // every fifth day and today
  await expect(month.locator(".axis").last()).toHaveText("9");
  await expect(month.locator('rect.hit[aria-label="Tue, Dec 1: 0 min"]')).toHaveCount(1);
});

test("play time per day: one platform is named in the heading, without a legend", async ({ page }) => {
  await openCards(page, {
    data: demo((d) => {
      d.daily["371"] = [
        { platform: "steam", id: "1", name: "A", day: "2026-12-09", minutes: 120 },
        { platform: "steam", id: "1", name: "A", day: "2026-12-02", minutes: 120 },
        { platform: "xbox", id: "2", name: "B", day: "2026-12-08", minutes: 300, est: true }, // a guess: not shown
        { platform: "battlenet", id: "3", name: "C", day: "2026-12-08", minutes: 30 }, // not a known platform
        { platform: "steam", id: "1", name: "A", day: "2025-01-01", minutes: 30 }, // outside the range
      ];
    }),
  });
  await mount(page, WEEK);
  const card = page.locator(WEEK);
  await expect(card.locator(".head")).toContainText("2 h this week on Steam");
  await expect(card.locator(".delta")).toHaveText("Same as the period before");
  await expect(card.locator(".legend")).toHaveCount(0);
  await expect(card.locator("path")).toHaveCount(1);
});

test("play time per day: less than before, and nothing at all", async ({ page }) => {
  await openCards(page, {
    data: demo((d) => {
      d.daily["371"] = [{ platform: "psn", id: "1", name: "A", day: "2026-12-01", minutes: 45 }];
    }),
  });
  await mount(page, WEEK);
  await expect(page.locator(`${WEEK} .delta`)).toHaveText("▼ 45 min vs the period before");
  await openCards(page, { data: demo((d) => (d.daily["371"] = [])) });
  await mount(page, WEEK);
  await expect(page.locator(`${WEEK} .big`)).toHaveText("0 min");
  await expect(page.locator(`${WEEK} .delta`)).toHaveCount(0);
});

test("gamer card: profile, platforms, stats, live game and limit", async ({ page }) => {
  await openCards(page);
  await mount(page, GAMER);
  const card = page.locator(GAMER);
  await expect(card.locator(".name")).toHaveText("Player One");
  await expect(card.locator("img.avatar")).toHaveAttribute("src", /^data:image\/svg/);
  await expect(card.locator(".chip")).toHaveText(["Steam", "Xbox · 23,450 G", "PlayStation · Level 214", "Epic Games"]);
  await expect(card.locator(".stat b")).toHaveText(["5h 54m", "28h 10m", "721h", "204"]);
  await expect(card.locator(".stat span")).toHaveText(["Today", "Last 7 days", "Lifetime", "Achievements"]);
  await expect(card.locator(".sub")).toHaveText("12 of 12 games played");
  await expect(card.locator(".now")).toHaveText("Playing Starfall Tactics on Steam");
  await expect(card.locator(".meter")).toBeVisible();
  await noErrors(page);
});

test("gamer card: a household player's name, and fallbacks", async ({ page }) => {
  const two = [...ONE, { entry_id: "e2", name: "Alex", picture: null, user_id: null }];
  await openCards(page, {
    data: demo((d) => {
      Object.assign(d.summary, { players: two, player: "e2" });
      d.summary.profiles.steam.avatar_url = "https://img.test/bad.png";
      d.summary.live = [{ ...d.summary.live[0], name: null }];
      d.summary.screen_time = { ...d.summary.screen_time, today: 120 };
    }),
  });
  await mount(page, GAMER, { entry_id: "e2" });
  await expect(page.locator(`${GAMER} .stat b`).first()).toHaveText("2h");
  const card = page.locator(GAMER);
  await expect(card.locator(".name")).toHaveText("Alex");
  await expect(card.locator("div.avatar")).toHaveCount(1); // the broken picture is replaced
  await expect(card.locator(".now")).toHaveText("Playing a game on Steam");

  await openCards(page, {
    data: demo((d) => {
      Object.assign(d.summary, { players: [...two.slice(0, 1), { ...two[1], name: "" }], player: "e2" });
      for (const p of Object.values(d.summary.profiles)) p.avatar_url = "javascript:alert(1)";
      d.summary.profiles.xbox.score = 0;
      d.summary.profiles.steam.score = 12; // Steam has no score to show
      delete d.summary.profiles.psn;
      d.summary.live = [];
    }),
  });
  await mount(page, GAMER);
  await expect(card.locator(".name")).toHaveText("Player One");
  await expect(card.locator("img")).toHaveCount(0);
  await expect(card.locator(".chip")).toHaveText(["Steam", "Xbox", "PlayStation", "Epic Games"]);
  await expect(card.locator(".now")).toHaveCount(0);

  await openCards(page, {
    data: demo((d) => {
      d.summary.profiles = {};
      d.summary.screen_time = null;
    }),
  });
  await mount(page, GAMER);
  await expect(card.locator(".name")).toHaveText("Player");
  await expect(card.locator(".stat b").first()).toHaveText("0m");
  await expect(card.locator(".meter")).toHaveCount(0);
});

test("text from the services is shown as text, never as markup", async ({ page }) => {
  const evil = '<img src=x onerror="window.pwned=1">';
  await openCards(page, {
    data: demo((d) => {
      d.summary.live = [{ ...d.summary.live[0], name: evil }];
      d.summary.profiles.steam.name = evil;
      d.summary.profiles.xbox.name = evil;
    }),
  });
  await mount(page, NOW_PLAYING, { title: evil });
  await mount(page, GAMER);
  await expect(page.locator(`${NOW_PLAYING} .game`)).toHaveText(evil);
  await expect(page.locator(`${NOW_PLAYING} .title`)).toHaveText(evil);
  await expect(page.locator(`${GAMER} .name`)).toHaveText(evil);
  expect(await page.evaluate(() => window.pwned)).toBeUndefined();
  await noErrors(page);
});


test("cards follow the dashboard's language: German, Spanish, French", async ({ page }) => {
  // The picker uses the page's language; the cards use the one in the user's profile.
  await openCards(page, { lang: "de-DE", hass: { locale: { language: "fr" } } });
  expect(await page.evaluate(() => window.customCards.map((c) => c.name))).toEqual([
    "GameLedger: Läuft gerade",
    "GameLedger: Spielzeit pro Tag",
    "GameLedger: Spielerkarte",
  ]);
  await mount(page, GAMER);
  const card = page.locator(GAMER);
  await expect(card.locator(".stat span")).toHaveText(["Aujourd’hui", "7 derniers jours", "Au total", "Succès"]);
  await expect(card.locator(".sub")).toContainText("jeux joués sur");
  await mount(page, NOW_PLAYING);
  await expect(page.locator(NOW_PLAYING).locator(".meter-text .dim")).toContainText("sur ");
  const labels = await page.evaluate(() => {
    const form = customElements.get("game-ledger-week-card").getConfigForm();
    return [form.schema.map((s) => form.computeLabel(s)), form.schema[2].selector.select.options.map((o) => o.label)];
  });
  expect(labels).toEqual([["Titre", "Joueur (laisser vide pour le premier)", "Jours"], ["7 jours", "14 jours", "30 jours"]]);
  await noErrors(page);
});

test("Spanish from the profile's language; a language without text stays English", async ({ page }) => {
  await openCards(page, { lang: "", hass: { language: "es" } }); // a page without a language: the picker is English
  expect(await page.evaluate(() => window.customCards[0].name)).toBe("GameLedger: now playing");
  await mount(page, WEEK, { days: 14 });
  await expect(page.locator(WEEK).locator(".head .dim").first()).toHaveText(/^últimos 14 días/);
  await openCards(page, { hass: { language: "nl" } });
  await mount(page, GAMER);
  await expect(page.locator(GAMER).locator(".stat span").first()).toHaveText("Today");
  await noErrors(page);
});
