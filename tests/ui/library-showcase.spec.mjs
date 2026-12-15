import { calls, data, expect, noErrors, open, test } from "./fixtures.mjs";

const toggle = "#shelf-toggle";
const gallery = "#shelf-gallery";

test("browse the selected shelf, open a game and update its purchase currency", async ({ page }) => {
  const shelf = { version: 123, lists: [["@Weekend", ["starfall tactics", "velocity circuit"]]], current: "@Weekend", show: "all" };
  await open(page, { user: { id: "collector" }, userData: { game_ledger_library_default: shelf },
    config: { currency: "USD" }, data: data(d => {
      d.games[0].price = 0;
      d.games[1].hero = ["http://img.test/bad-wide", "http://img.test/wide"];
    }) });
  const panel = page.locator(gallery);
  await expect(panel).toBeHidden();
  await page.click(toggle);
  await expect(panel.locator(".shelf-label")).toHaveText("Weekend");
  await expect(panel.locator(".shelf-rail button")).toHaveCount(2);
  await expect(panel.locator(".shelf-value")).toContainText("$0.00 USD");
  await expect(panel).toContainText("1 copy without a price");
  await panel.getByRole("button", { name: "Starfall Tactics" }).click();
  await expect(panel.locator("h3")).toHaveText("Starfall Tactics");
  await expect(panel.locator(".shelf-panorama img")).toHaveAttribute("src", "http://img.test/wide");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("ArrowLeft");
  await expect(panel.locator("h3")).toHaveText("Velocity Circuit");
  await page.keyboard.press("ArrowRight");
  await expect(panel.locator("h3")).toHaveText("Starfall Tactics");
  await panel.locator(".shelf-motion").click();
  await expect(panel.locator(".shelf-motion")).toHaveAttribute("aria-pressed", "true");
  await panel.locator(".shelf-open").click();
  const modal = page.locator("#modal");
  const currency = modal.getByLabel("Currency");
  await currency.selectOption("CAD");
  await modal.getByLabel("Price paid").fill("14.5");
  await modal.getByLabel("Price paid").blur();
  await expect(modal.locator(".your-notes")).toContainText("Saved");
  await currency.selectOption("EUR");
  await expect.poll(async () => (await calls(page, "set_notes")).map(c => c.currency)).toEqual(["CAD", "EUR"]);
  await page.keyboard.press("Escape");
  await expect(panel.locator(".shelf-value strong")).toHaveCount(2);
  await expect(panel.locator(".shelf-open")).toBeFocused();
  await expect(panel.locator(".shelf-value")).toContainText("€14.50 EUR");
  await expect(panel).toContainText("0 copies without a price");
  await page.fill("#q", "Velocity");
  await expect(panel.locator(".shelf-value strong")).toHaveCount(1);
  await expect(panel.getByLabel("Next game")).toBeDisabled();
  await page.fill("#q", "no such game");
  await expect(panel).toBeHidden();
  await page.fill("#q", "");
  await page.click("#manage");
  await expect(panel).toBeHidden();
  await page.click("#manage");
  await expect(panel).toBeVisible();
  await page.click(toggle);
  await expect(panel).toBeHidden();
  await noErrors(page);
});

test("large shelves keep a small cover window and support still art and unplayed games on a phone", async ({ page }) => {
  await page.setViewportSize({width: 320, height: 700});
  await page.emulateMedia({reducedMotion: "reduce"});
  await open(page, { data: data(d => {
    d.games = Array.from({ length: 5000 }, (_, i) => ({ ...d.games[1], id: String(i+1), name: "Archive " + String(i).padStart(4,"0"),
      price: i === 0 ? 12 : null, minutes: 0, ach_total: 0, ach_unlocked: 0, last_played: null, hero: null, cover: null }));
  }) });
  await page.selectOption("#show", "all");
  await page.selectOption("#sort", "name");
  await page.click(toggle);
  const panel = page.locator(gallery);
  await expect(panel.locator(".shelf-motion")).toBeHidden();
  await expect(panel.locator(".shelf-rail button")).toHaveCount(7);
  await expect(panel.locator(".shelf-rail .fallback")).toHaveCount(7);
  await expect(panel.locator(".shelf-value strong")).toHaveText("12");
  await expect(panel).toContainText("4,999 copies without a price");
  await panel.getByLabel("Previous game").click();
  await expect(panel.locator("h3")).toHaveText("Archive 4999");
  await expect(panel).toContainText("Not played");
  await panel.getByLabel("Next game").click();
  await expect(panel.locator("h3")).toHaveText("Archive 0000");
  expect(await panel.evaluate(el => el.scrollWidth <= el.clientWidth)).toBeTruthy();
  await noErrors(page);
});

test("one tile counts each purchased copy once and keeps different currencies apart", async ({ page }) => {
  const fixture = data(d => {
    const base = d.games[1];
    Object.assign(base, {price: 25, currency: "USD", minutes: 60});
    d.games.push({...base, platform: "xbox", id: "second", price: 75, currency: "CAD", minutes: 120},
      {...base, platform: "epic", id: "third", price: 5, currency: "USD", minutes: 120},
      {...base, platform: "pc", id: "fourth", price: null, currency: null, minutes: 600});
  });
  await open(page, {data: fixture});
  await page.fill("#q", "Starfall Tactics");
  await page.click(toggle);
  const panel = page.locator(gallery);
  await expect(panel.locator(".shelf-rail button")).toHaveCount(1);
  await expect(panel.locator(".shelf-value strong")).toHaveText(["CA$75.00 CAD", "$30.00 USD"]);
  await expect(panel.locator(".shelf-value")).toContainText("1 copy without a price");
  await page.click("#year-to-date");
  await expect(page.locator(".story")).toContainText("$10.00 per hour played");
  await expect(page.locator(".story")).toContainText("CA$37.50 per hour played");
  await noErrors(page);
});

test("closing a game removed by a filter returns focus to the showcase toggle", async ({ page }) => {
  const fixture = data(d => { d.summary.player = "one"; });
  await open(page, {data: fixture});
  await page.fill("#q","Starfall Tactics");
  await page.selectOption("#status","none");
  await page.click(toggle);
  await page.click(".shelf-open");
  await page.locator(".your-notes").getByLabel("Status").selectOption("playing");
  await expect(page.locator(".your-notes")).toContainText("Saved");
  expect((await calls(page,"set_notes")).at(-1).entry_id).toBe("one");
  await page.keyboard.press("Escape");
  await expect(page.locator(toggle)).toBeFocused();
  await page.selectOption("#status","playing");
  await page.click(".shelf-open");
  await page.locator(".your-notes").getByLabel("Status").selectOption("");
  await expect(page.locator(".your-notes")).toContainText("Saved");
  await page.keyboard.press("Escape");
  await expect(page.locator(toggle)).toBeFocused();
  await noErrors(page);
});

test("a saved custom cover fills in when a shelf has no wide artwork", async ({page}) => {
  const art = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=";
  const prefs = {version: 12, records: {"/game/steam/900001": {art}}};
  await open(page, {user: {id: "collector"}, userData: {game_ledger_library_default: prefs}});
  await page.fill("#q", "Starfall Tactics");
  await page.click(toggle);
  await expect(page.locator(".shelf-panorama img")).toHaveAttribute("src", art);
  await expect(page.locator(".shelf-rail img")).toHaveAttribute("src", art);
  await noErrors(page);
});
