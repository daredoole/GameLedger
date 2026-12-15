// Shared fixtures: a page with the panel mounted against synthetic data, and V8 coverage.
import { existsSync, readFileSync } from "node:fs";
import { extname, join, resolve } from "node:path";
import { test as base, expect } from "@playwright/test";
import MCR from "monocart-coverage-reports";
import { coverageOptions } from "./coverage.mjs";

const ROOT = resolve(import.meta.dirname, "../..");
export const DEMO = JSON.parse(readFileSync(join(import.meta.dirname, "fixtures/demo.json"), "utf8"));
export const NOW = DEMO.generated_at * 1000;
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".png": "image/png", ".json": "application/json" };
// 1x1 transparent PNG for image URLs that should load.
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=", "base64");

/** A deep copy of the demo data, changed by `edit` when given. */
export function data(edit) {
  const copy = structuredClone(DEMO);
  if (edit) edit(copy);
  return copy;
}

export const test = base.extend({
  page: async ({ page }, use) => {
    await page.coverage.startJSCoverage({ resetOnNavigation: false });
    // Everything is served locally: the repository under http://ledger.test, images under http://img.test.
    await page.route("http://ledger.test/**", (route) => {
      const path = new URL(route.request().url()).pathname;
      const file = join(ROOT, path === "/" ? "tests/ui/harness.html" : path);
      if (!existsSync(file)) return route.fulfill({ status: 404, body: "" });
      return route.fulfill({ body: readFileSync(file), contentType: TYPES[extname(file)] });
    });
    await page.route("http://img.test/**", (route) =>
      route.request().url().includes("/bad")
        ? route.fulfill({ status: 404, body: "" })
        : route.fulfill({ body: PNG, contentType: "image/png" }),
    );
    await use(page);
    const coverage = await page.coverage.stopJSCoverage();
    await MCR(coverageOptions).add(coverage);
  },
});

/**
 * Open the panel. Options: data (object), fail ({kind: true}), narrow, hassFirst, mount,
 * storage ({key: value} for localStorage), query (search string), now (epoch ms),
 * delay ({kind: ms} on the page clock before a command answers), players ({entry_id: data}), user and
 * userData (Home Assistant's per-user frontend storage, {key: value}), themes (hass.themes, e.g. {darkMode: false})
 * config (hass.config, e.g. {currency: "USD"}) and route (the panel's path in Home Assistant, e.g. "" or "/game/steam/1"; turns on its router stand-in).
 */
export async function keepCoverage(page) {
  if (new URL(page.url()).origin === "http://ledger.test") {
    // A second load in one test: keep the first page's coverage before it is replaced.
    await MCR(coverageOptions).add(await page.coverage.stopJSCoverage());
    await page.coverage.startJSCoverage({ resetOnNavigation: false });
  }
}

export async function open(page, opts = {}) {
  await keepCoverage(page);
  await page.clock.install({ time: opts.now ?? NOW });
  const cfg = {
    views: opts.views,
    data: opts.data ?? DEMO,
    fail: opts.fail ?? {},
    delay: opts.delay ?? {},
    narrow: opts.narrow,
    hassFirst: opts.hassFirst,
    mount: opts.mount,
    players: opts.players,
    user: opts.user,
    userData: opts.userData,
    themes: opts.themes,
    route: opts.route,
    config: opts.config,
    states: opts.states,
    language: opts.language,
    locale: opts.locale,
  };
  await page.addInitScript(
    ([c, storage]) => {
      window.__GL__ = c;
      if (!c.views) localStorage.glOverview = "1";
      if (storage && !sessionStorage.seeded) {
        for (const [k, v] of Object.entries(storage)) localStorage.setItem(k, v);
        sessionStorage.seeded = "1";
      }
    },
    [cfg, opts.storage],
  );
  await page.goto("http://ledger.test/" + (opts.query ?? ""));
  // The harness defines window.mount once the panel module has loaded, which can be after the load event.
  if (opts.mount === false) await page.waitForFunction(() => typeof window.mount === "function");
  if (opts.mount !== false && !(opts.fail && opts.fail.summary)) {
    const first = page.locator("#kpis .kpi").first();
    if (opts.views) await expect(first).toBeAttached();
    else await expect(first).toBeVisible();
  }
  return page;
}

/** Messages the panel sent, by command name. */
export const calls = (page, kind) =>
  page.evaluate((k) => window.calls.filter((m) => m.type === "game_ledger/" + k), kind);

/** Fail the test on any uncaught page error. */
export async function noErrors(page) {
  expect(await page.evaluate(() => window.errors)).toEqual([]);
}

/** Simulate a short press and a release across separate TV controller polls. */
export async function tvController(page) {
  await page.clock.pauseAt(await page.evaluate(()=>Date.now()+1000));
  await page.evaluate(()=>{
    window.pad={buttons:[],axes:[]};
    Object.defineProperty(navigator,"getGamepads",{value:()=>[window.pad]});
  });
  return async button=>{
    // The clock stays paused while dialogs open. Let TV mode observe a released
    // pad after a focus or connection change before starting a fresh press.
    await page.clock.runFor(100);
    await page.evaluate(i=>window.pad.buttons={[i]:{pressed:true}},button);
    await page.clock.runFor(150);
    await page.evaluate(()=>window.pad.buttons=[]);
    await page.clock.runFor(150);
  };
}

export { expect };
