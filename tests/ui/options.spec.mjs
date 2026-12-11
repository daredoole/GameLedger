// Options in Settings: admins change what Home Assistant's options form has, and GameLedger reloads.
import { data, expect, noErrors, open, test } from "./fixtures.mjs";

const ADMIN = { id: "u-admin", name: "Admin", is_admin: true };
const OPTIONS = {
  show_panel: true,
  idle_minutes: 10,
  track_friends: true,
  weekly_report: false,
  person: "person.alex",
  workday: null,
  chores: "todo.gone",
  chore_minutes: 15,
  devices: ["switch.moonlight"],
};
const state = (name) => ({ state: "on", attributes: name ? { friendly_name: name } : {} });
const STATES = {
  "person.alex": state("Alex"),
  "person.sam": state("Sam"),
  "binary_sensor.workday": state("Workday"),
  "todo.chores": state("Chores"),
  "switch.moonlight": state("Moonlight"),
  "media_player.steam_deck": state("Steam Deck"),
  "input_boolean.streaming": state(),
  "light.kitchen": state("Kitchen"),
};
const withOptions = (edit) =>
  data((d) => {
    d.options = { options: structuredClone(OPTIONS) };
    d.set_options = { options: OPTIONS };
    edit?.(d);
  });

const section = (page) =>
  page.locator("#settings section").filter({ has: page.getByRole("heading", { name: "Options", exact: true }) });
const calls = (page, kind) => page.evaluate((k) => window.calls.filter((c) => c.type === `game_ledger/${k}`), kind);
const openSettings = async (page) => {
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(page.locator("#settings")).toBeVisible();
};

test("an admin changes every option and GameLedger reloads", async ({ page }) => {
  await open(page, { user: ADMIN, data: withOptions(), states: STATES });
  await openSettings(page);
  const opts = section(page);
  await expect(opts.getByLabel("Track friends")).toBeChecked();
  await expect(opts.getByLabel("Weekly and monthly reports")).not.toBeChecked();
  await expect(opts.getByLabel("Person")).toHaveValue("person.alex");
  await expect(opts.getByLabel("Person").locator("option")).toHaveText(["None", "Alex", "Sam"]);
  // A list that is gone stays chosen, marked missing.
  await expect(opts.getByLabel("Chore list")).toHaveValue("todo.gone");
  await expect(opts.getByLabel("Chore list").locator("option:checked")).toHaveText("todo.gone (missing)");
  await expect(opts.locator(".chip")).toHaveText(["Moonlight✕"]);

  await opts.getByLabel("Show Games in the sidebar").uncheck();
  await opts.getByLabel("Weekly and monthly reports").check();
  await opts.getByLabel("Idle after").fill("23");
  await opts.getByLabel("Idle after").dispatchEvent("change");
  await expect(opts.getByLabel("Idle after")).toHaveValue("25"); // to the nearest 5
  await opts.getByLabel("Minutes per chore").fill("500");
  await opts.getByLabel("Minutes per chore").dispatchEvent("change");
  await expect(opts.getByLabel("Minutes per chore")).toHaveValue("120");
  await opts.getByLabel("Minutes per chore").fill("");
  await opts.getByLabel("Minutes per chore").dispatchEvent("change");
  await expect(opts.getByLabel("Minutes per chore")).toHaveValue("5");
  await opts.getByLabel("Person").selectOption("");
  await opts.getByLabel("Workday sensor").selectOption("binary_sensor.workday");
  await opts.getByLabel("Chore list").selectOption("todo.chores");

  const add = opts.getByLabel("Add a handheld or streaming device");
  await expect(add.locator("option")).toHaveText(["Add…", "input_boolean.streaming", "Steam Deck", "Workday"]);
  await add.selectOption("media_player.steam_deck");
  await add.selectOption(""); // nothing
  await opts.getByRole("button", { name: "Remove Moonlight" }).click();
  await expect(opts.locator(".chip")).toHaveText(["Steam Deck✕"]);

  const before = (await calls(page, "summary")).length;
  await opts.getByRole("button", { name: "Save options" }).click();
  await expect(opts.getByRole("status")).toHaveText("Saved. GameLedger is restarting with the new options.");
  const sent = (await calls(page, "set_options")).at(-1);
  expect(sent).toEqual({
    type: "game_ledger/set_options",
    show_panel: false,
    idle_minutes: 25,
    track_friends: true,
    weekly_report: true,
    person: null,
    workday: "binary_sensor.workday",
    chores: "todo.chores",
    chore_minutes: 5,
    devices: ["media_player.steam_deck"],
  });
  // GameLedger reloads: the page waits until it answers again, then loads anew.
  await page.evaluate(() => (window.__GL__.fail.summary = true));
  await page.clock.runFor(3000);
  await page.evaluate(() => delete window.__GL__.fail.summary);
  await page.clock.runFor(1000);
  await expect.poll(async () => (await calls(page, "summary")).length).toBeGreaterThan(before + 3);
  await expect(page.locator("#kpis .kpi").first()).toBeVisible();
  await noErrors(page);
});

test("twenty devices at most, and a save that fails says why", async ({ page }) => {
  const many = Object.fromEntries(
    Array.from({ length: 21 }, (_, i) => [`switch.s${String(i).padStart(2, "0")}`, state()]),
  );
  await open(page, {
    user: ADMIN,
    data: withOptions((d) => (d.options.options.devices = [])),
    states: many,
    fail: { set_options: { code: "invalid_format", message: "bad option" } },
  });
  await openSettings(page);
  const opts = section(page);
  const add = opts.getByLabel("Add a handheld or streaming device");
  for (let i = 0; i < 21; i++) await add.selectOption(`switch.s${String(i).padStart(2, "0")}`);
  await expect(opts.locator(".chip")).toHaveCount(20);
  await opts.getByRole("button", { name: "Save options" }).click();
  await expect(opts.getByRole("status")).toHaveText("Not saved: bad option");
  await noErrors(page);
});

test("options that cannot be read, and players who are not admins", async ({ page }) => {
  await open(page, { user: ADMIN, fail: { options: { code: "unauthorized", message: "Unauthorized" } } });
  await openSettings(page);
  await expect(section(page)).toContainText("Could not read the options: Unauthorized");

  await open(page, { user: { id: "u-kid", name: "Kid", is_admin: false }, data: withOptions() });
  await openSettings(page);
  await expect(section(page)).toHaveCount(0);
  expect(await calls(page, "options")).toEqual([]);
  await noErrors(page);
});

test("a GameLedger that does not come back still loads the page in the end", async ({ page }) => {
  await open(page, { user: ADMIN, data: withOptions() });
  await openSettings(page);
  await section(page).getByRole("button", { name: "Save options" }).click();
  await page.evaluate(() => (window.__GL__.fail.summary = true));
  await page.clock.runFor(21000);
  await expect(page.locator("#sync")).toContainText("GameLedger is not loaded");
});
