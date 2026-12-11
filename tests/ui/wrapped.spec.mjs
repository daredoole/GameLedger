// Wrapped: a year in review to scroll through, with a card to save or share.
import { data, expect, noErrors, NOW, open, test } from "./fixtures.mjs";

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
  await expect(slides(page).nth(2)).toContainText("your biggest day was Saturday, Mar 7 (6h 50m)");
  await expect(slides(page).nth(3)).toContainText("9days in a row");
  await expect(slides(page).nth(3)).toContainText("4h 5mlongest session, Starfall Tactics");
  await expect(slides(page).nth(4)).toContainText("Mostly Strategy, RPG");
  await expect(slides(page).nth(4)).toContainText("You were a night owl.");
  await expect(slides(page).nth(5)).toContainText("1,234");
  await expect(slides(page).nth(5)).toContainText("7 games played for the first time");
  await expect(slides(page).nth(5)).toContainText("Rarest: “Iron Will” in Starfall Tactics, held by 0.8% of players.");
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
  await expect(slides(page)).toHaveCount(6); // no style slide
  await expect(slides(page).nth(0)).toContainText(`Your ${YEAR - 1} in games1 h`);
  await expect(slides(page).nth(0)).toContainText("of play over 1 day");
  await expect(slides(page).nth(0)).toContainText(`as much as ${YEAR - 2}`);
  await expect(slides(page).nth(0).locator(".wr-note")).toHaveCount(0);
  await expect(slides(page).nth(1)).toContainText("Unknown game1 h");
  await expect(slides(page).nth(1).locator("ol")).toHaveCount(0);
  await expect(slides(page).nth(2)).toContainText("1 h in January.");
  await expect(slides(page).nth(3)).toContainText("—days in a row");
  await expect(slides(page).nth(3)).toContainText("—no tracked sessions");
  await expect(slides(page).nth(4)).toContainText("0unlocked, and 1 game played for the first time");
  await expect(slides(page).nth(4)).not.toContainText("Rarest");
  await expect(slides(page).nth(5).getByRole("img")).toHaveAccessibleName(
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
  await expect(slides(page).nth(4)).toHaveText(/Your styleYou were a night owl\.$/);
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
  await expect(slides(page).nth(4)).toHaveText("Your styleMostly Strategy, RPG");
  await noErrors(page);
});

test("an empty year, a failed load, and answers that arrive too late", async ({ page }) => {
  await open(page, {
    data: data((d) => (d.wrapped = { [YEAR]: { ...SPARSE, year: YEAR, minutes: 0 } })),
    fail: {},
  });
  await openIt(page);
  await expect(slides(page)).toHaveCount(1);
  await expect(slides(page)).toContainText(`No play recorded in ${YEAR}.`);
  await page.getByRole("button", { name: String(YEAR - 1) }).click(); // the harness has nothing for it
  await expect(slides(page)).toContainText("Wrapped could not load.");
  await page.keyboard.press("Escape");
  await open(page, { data: data((d) => (d.wrapped = { [YEAR]: REVIEW })), fail: { wrapped: true } });
  await openIt(page);
  await expect(slides(page)).toContainText("Wrapped could not load.Try again in a moment.");
  await page.keyboard.press("Escape");

  await open(page, { data: data((d) => (d.wrapped = { [YEAR]: REVIEW })), delay: { wrapped: 500 } });
  await openIt(page);
  await expect(page.locator("#wrapped .wr-slides")).toHaveAttribute("aria-busy", "true");
  await expect(slides(page)).toHaveText(["Loading…"]);
  await page.getByRole("button", { name: "Close Wrapped" }).click();
  await page.clock.runFor(600);
  await openIt(page); // a second ask, then a third before it answers: only the last one lands
  await page.getByRole("button", { name: String(YEAR - 1) }).click();
  await page.getByRole("button", { name: String(YEAR) }).click();
  await page.clock.runFor(600);
  await expect(slides(page)).toHaveCount(7);
  await expect(page.locator("#wrapped .wr-slides")).not.toHaveAttribute("aria-busy", /.*/);
  await noErrors(page);
});
