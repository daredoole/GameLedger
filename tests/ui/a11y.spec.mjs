// Accessibility: axe finds no WCAG 2.2 AA problems on any view, in dark and light, on a 360 px phone,
// and everything works from the keyboard.
import AxeBuilder from "@axe-core/playwright";
import { data, expect, keepCoverage, NOW, open, test, noErrors } from "./fixtures.mjs";

const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const ADMIN = { id: "u-admin", name: "Admin", is_admin: true };

// label-content-name-mismatch is experimental in axe and counts text hidden from assistive technology.
// Every labelled control here starts its name with its visible label (a game's or friend's name).
async function noViolations(page, include) {
  let axe = new AxeBuilder({ page }).withTags(TAGS).disableRules(["label-content-name-mismatch"]);
  if (include) axe = axe.include(include);
  const { violations } = await axe.analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}

for (const [name, opts] of [
  ["dark", {}],
  ["light", { themes: { darkMode: false }, storage: { glLook: JSON.stringify({ theme: "light" }) } }],
]) {
  test(`period breakdown passes axe in ${name}`, async ({ page }) => {
    await open(page, {data:data(d=>d.adjustments=[]),...opts});
    await page.click("#explain-period");
    await expect(page.locator(".time-proof [role=status] .part").first()).toBeVisible();
    await noViolations(page, "#studio");
    await noErrors(page);
  });

  test(`history explorer passes axe in ${name}`, async ({ page }) => {
    await open(page, opts);
    await page.click("#explore-history");
    await expect(page.locator(".chron-grid")).toBeVisible();
    await noViolations(page, "#studio");
    await noErrors(page);
  });

  test(`session preview controls pass axe in ${name}`, async ({ page }) => {
    const fixture = data(d => {
      d.import_steam_log = {
        added: 11, overlapping: 0, not_in_library: 0, total_seconds: 1320,
        sample: Array.from({ length: 10 }, (_, i) => ({ name: "Orbit", start: 1738689300 + 3600 * i, seconds: 120 })),
        titles: ["Rally"], remaining: [[0, 1738725300, 120]],
      };
    });
    await open(page, { user: ADMIN, data: fixture, ...opts });
    await page.getByRole("button", { name: "Settings", exact: true }).click();
    await page.getByLabel("Steam process log").setInputFiles({
      name: "gameprocess_log.txt", mimeType: "text/plain", buffer: Buffer.from("Synthetic session"),
    });
    await page.getByRole("button", { name: "Newest first" }).click();
    await expect(page.locator(".import-review li strong").first()).toHaveText("Rally");
    await noViolations(page, "#settings");
    await noErrors(page);
  });

  test(`every view passes axe in ${name}`, async ({ page }) => {
    await open(page, { user: ADMIN, ...opts });
    expect(await page.evaluate(() => document.documentElement.dataset.theme ?? "dark")).toBe(name);
    await noViolations(page);
    await page.locator("#library .tile").first().click();
    await expect(page.locator("#modal")).toBeVisible();
    await noViolations(page, "#modal");
    await page.keyboard.press("Escape");
    await page.locator("#friends .friend").first().click();
    await expect(page.locator("#modal")).toBeVisible();
    await noViolations(page, "#modal");
    await page.keyboard.press("Escape");
    for (const button of ["Settings", "Look and feel"]) {
      await page.getByRole("button", { name: button, exact: true }).click();
      await expect(page.getByRole("dialog", { name: button })).toBeVisible();
      await noViolations(page, "#settings");
      await page.keyboard.press("Escape");
    }
    await page.locator("#find").click();
    await page.keyboard.type("star");
    await expect(page.locator("#find-dlg")).toBeVisible();
    await noViolations(page, "#find-dlg");
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Wrapped" }).click();
    await expect(page.locator("#wrapped")).toBeVisible();
    await noViolations(page, "#wrapped");
  });
}

for (const name of ["midnight", "light"]) {
  test(`Controller check passes axe in ${name}`, async ({ page }) => {
    await open(page, { views: true, storage: { glLook: JSON.stringify({ theme: name }) } });
    await page.evaluate(() => Object.defineProperty(navigator, "getGamepads", {
      value: () => [{ buttons: [{ pressed: true }], axes: [0.8, 0] }],
    }));
    await page.click("#test-pad");
    expect(await page.evaluate(() => document.documentElement.dataset.theme ?? "midnight")).toBe(name);
    await page.locator("#pad-check").evaluate(el => Promise.all(el.getAnimations().map(a => a.finished)));
    await noViolations(page, "#pad-check");
    await noErrors(page);
  });
}

test("no sideways scrolling at 320 px, with room for wider fonts than these", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 780 });
  await open(page, { user: ADMIN });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
});

test("a 360 px phone: no sideways scrolling, and axe passes", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await open(page, { user: ADMIN });
  const wide = () => page.evaluate(() => document.documentElement.scrollWidth);
  expect(await wide()).toBeLessThanOrEqual(360);
  await noViolations(page);
  for (const button of ["Settings", "Look and feel"]) {
    await page.getByRole("button", { name: button, exact: true }).click();
    const dlg = page.getByRole("dialog", { name: button });
    await expect(dlg).toBeVisible();
    const box = await dlg.boundingBox();
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(360);
    await page.keyboard.press("Escape");
  }
  await page.locator("#library .tile").first().click();
  const box = await page.locator("#modal").boundingBox();
  expect(box.x + box.width).toBeLessThanOrEqual(360);
  expect(await wide()).toBeLessThanOrEqual(360);
});

test("everything opens and closes from the keyboard, and focus comes back", async ({ page }) => {
  await open(page, { user: ADMIN });
  // Header buttons: open with Enter, close with Escape, focus returns to the button.
  for (const name of ["Settings", "Look and feel"]) {
    const button = page.getByRole("button", { name, exact: true });
    await button.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("dialog", { name })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(button).toBeFocused();
  }
  // Most played rows and library tiles open a game with Enter or Space.
  for (const [target, key] of [
    [page.locator(".top-row").first(), "Enter"],
    [page.locator(".top-row").nth(1), " "],
    [page.locator("#library .tile").first(), "Enter"],
  ]) {
    await target.focus();
    await page.keyboard.press(key);
    await expect(page.locator("#modal")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator("#modal")).toBeHidden();
    await expect(target).toBeFocused();
  }
  // Every focusable control shows a visible focus ring.
  const ringless = await page.evaluate(() => {
    const out = [];
    for (const el of document.querySelectorAll("button, [tabindex='0'], a[href], input, select")) {
      if (!el.offsetParent) continue;
      el.focus({ focusVisible: true });
      if (document.activeElement !== el) continue;
      const s = getComputedStyle(el);
      if ((s.outlineStyle === "none" || parseFloat(s.outlineWidth) === 0) && s.boxShadow === "none")
        out.push(el.outerHTML.slice(0, 80));
    }
    return out;
  });
  expect(ringless).toEqual([]);
});

test("the dashboard cards pass axe", async ({ page }) => {
  await keepCoverage(page);
  await page.clock.install({ time: NOW });
  const d = data((x) => Object.assign(x.summary, { players: [{ entry_id: "e1", name: "Player One" }], player: "e1" }));
  await page.addInitScript((c) => (window.__GL__ = c), { data: d, fail: {}, delay: {} });
  await page.goto("http://ledger.test/tests/ui/cards.html");
  await expect(page.locator("body[data-ready]")).toBeAttached();
  for (const tag of ["game-ledger-now-playing-card", "game-ledger-week-card", "game-ledger-gamer-card"]) {
    await page.evaluate((t) => void window.mountCard(t, {}), tag);
  }
  await expect(page.locator("game-ledger-gamer-card")).toBeAttached();
  await page.waitForTimeout(300);
  await noViolations(page);
});

test("phone library tools, monthly story and journal stay accessible",async({page})=>{
  await page.setViewportSize({width:375,height:667});
  await open(page,{views:true});
  for(const [view,controls] of [["collection",["#board","#library-tools"]],["activity",["#story","#year-to-date","#compare-play"]],["hero",["#edit-home","#edit-showcase"]]]){
    await page.locator(".jumps [aria-controls="+view+"]").click();
    for(const selector of controls){
      await page.click(selector);
      await expect(page.locator("#studio")).toBeVisible();
      if(selector==="#story"){
        await page.fill(".goal-form .search","Complete the final chapter");
        await page.getByRole("button",{name:"Add goal"}).click();
        await page.getByRole("checkbox",{name:"Complete the final chapter"}).check();
      }
      await noViolations(page,"#studio");
      expect(await page.locator(".studio-scroll").evaluate(el=>el.scrollWidth-el.clientWidth)).toBeLessThanOrEqual(1);
      await page.keyboard.press("Escape");
    }
  }
  await page.click("#hero .game-link");
  await page.click(".journal summary");
  await noViolations(page,".journal");
  const session = page.locator("#modal .sessions button").first();
  await session.press("Enter");
  await expect(page.locator("#session")).toBeVisible();
  await noViolations(page,"#session");
  await page.keyboard.press("Escape");
  await expect(session).toBeFocused();
  await noErrors(page);
});

test("library showcase on a narrow phone", async ({page})=>{
  await page.setViewportSize({width:360,height:740});
  await open(page,{language:"de"});
  await page.click("#shelf-toggle");
  await noViolations(page,"#shelf-gallery");
  await noErrors(page);
});
