import { expect, noErrors, open, test } from "./fixtures.mjs";

const user = { id: "reader" }, key = "game_ledger_library_default";
const local = JSON.stringify(["glLibrary", user.id, null]);
const goal = { day: "2026-12-09", text: "Find <five> keys" };
const account = {
  sessionNotes: {
    '["steam","900001",100]': { text: "Revisit the east gate", picture: "data:image/png;base64,AA==" },
    '["steam","900001",200]': { text: "Other note", picture: "https://untrusted.invalid/image.png" },
  },
  version: 23, plans: [goal], q: "Starfall", lists: [],
  records: {
    "/game/steam/900001": { objective: "Explore the cave", entries: [{ day: "2026-12-08", text: "Reached the lighthouse" }] },
    "/game/steam/900002": { review: "Worth playing again" },
  },
};
const library = page => page.click("[aria-controls=collection]");
const review = page => page.click("#review-settings");
const keep = (page, copy) => page.locator(".settings-copy").nth(copy).getByText("Keep this copy").click();
const remote = page => page.evaluate(k => window.userData[k], key);

test("a stale search never replaces another device's journal or goals", async ({ page }) => {
  await open(page, { views: true, user, userData: { [key]: { version: 11, lists: [] } } });
  await library(page);
  await page.evaluate(([k, value]) => { window.userData[k] = value; }, [key, account]);
  await page.fill("#q", "Vel");
  await expect(page.locator("#review-settings")).toBeVisible();
  await page.fill("#q", "Velocity");
  expect(await remote(page)).toEqual(account);
  await page.clock.runFor(300001);
  await review(page);
  const copies = page.locator(".settings-copy");
  await copies.last().locator("summary").click();
  await expect(copies.last()).toContainText(goal.text);
  await expect(copies.last()).toContainText("Revisit the east gate");
  await expect(copies.last().locator("img")).toHaveCount(1);
  await expect(copies.last()).toContainText("Reached the lighthouse");
  await expect(copies.last()).toContainText("Explore the cave");
  const file = page.waitForEvent("download");
  await copies.first().getByText("Download settings").click();
  expect((await file).suggestedFilename()).toBe("gameledger-settings.json");
  await keep(page, 1);
  await expect(page.locator("#q")).toHaveValue("Starfall");
  await expect(page.locator("#review-settings")).toBeHidden();
  expect(await remote(page)).toEqual(account);
  await noErrors(page);
});

test("unsent changes survive reload and keeping them checks the latest revision again", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 820 });
  const saved = { version: 60, pending: 10, lists: [], q: "Velocity" };
  await open(page, { views: true, user, storage: { [local]: JSON.stringify(saved) }, userData: { [key]: account } });
  await library(page);
  await expect(page.locator("#q")).toHaveValue("Velocity");
  await review(page);
  await page.evaluate(k => { window.userData[k].version++; }, key);
  await keep(page, 0);
  await expect(page.locator("#review-settings")).toBeVisible();
  expect((await remote(page)).version).toBe(24);
  await review(page);
  await keep(page, 0);
  await expect.poll(async () => (await remote(page)).q).toBe("Velocity");
  await expect(page.locator("#review-settings")).toBeHidden();
  await noErrors(page);
});

test("a removed account copy can be backed up before resolving a conflict", async ({ page }) => {
  await open(page, { views: true, user, userData: { [key]: account } });
  await library(page);
  await page.evaluate(k => { delete window.userData[k]; }, key);
  await page.fill("#q", "Vel");
  await review(page);
  const file = page.waitForEvent("download");
  await page.locator(".settings-copy").last().getByText("Download settings").click();
  await file;
  await keep(page, 1);
  await expect(page.locator("#q")).toHaveValue("");
  await noErrors(page);
});

test("a burst of edits queues only confirmed versions and keeps the last edit on failure", async ({ page }) => {
  await open(page, { views: true, user, delay: { save_preferences: 7000 } });
  await library(page);
  await page.fill("#q", "V");
  await page.fill("#q", "Vel");
  await page.clock.runFor(7100);
  await expect.poll(async () => (await remote(page))?.q).toBe("V");
  await page.fill("#q", "Velocity");
  await page.evaluate(() => { window.__GL__.fail.save_preferences = true; });
  await page.clock.runFor(7100);
  await expect(page.locator("#cloud-warning")).toBeVisible();
  expect(await page.evaluate(k => JSON.parse(localStorage[k]).q, local)).toBe("Velocity");
  await noErrors(page);
});
