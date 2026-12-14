// Synthetic Gamepad API input. No hardware, hardware names or player data required.
import { expect, noErrors, open, test } from "./fixtures.mjs";

async function setup(page, language = "en") {
  await open(page, { views: true, language });
  await page.clock.pauseAt(await page.evaluate(() => Date.now() + 1000));
  await page.evaluate(() => {
    window.reads = 0;
    window.pads = [];
    Object.defineProperty(navigator, "getGamepads", { value: () => {
      window.reads++;
      if (!window.pads) throw Error("private error");
      return window.pads;
    } });
  });
}

function pad(pressed = [], axes = []) {
  return { buttons: Object.fromEntries(pressed.map(i => [i, { pressed: true }])), axes };
}

async function input(page, pads, ms = 150) {
  await page.evaluate(value => { window.pads = value; }, pads);
  await page.clock.runFor(ms);
}

test("Controller check handles unavailable, sparse and disconnected pads, and stops reading on close", async ({ page }) => {
  await setup(page);
  const reads = () => page.evaluate(() => window.reads);
  const check = page.locator("#pad-check");
  await input(page, null);
  expect(await reads()).toBe(0);
  await page.click("#test-pad");
  await expect(check).toContainText("HTTPS");
  await expect(check).not.toContainText("private error");
  await input(page, [null]);
  await expect(check).toContainText("No controller detected");
  await input(page, [null, pad([0, 12]), pad([], [0.59, 0])]);
  const units = check.locator(".pad-unit");
  await expect(units).toHaveCount(2);
  await expect(units.first()).toContainText("Controller 2");
  await expect(units.first().locator("[data-held]")).toHaveCount(2);
  await expect(units.last()).toContainText("Neutral");
  await input(page, [null, pad([1, 13, 14, 15]), pad([], [-0.6, 0.18])]);
  await expect(units.last()).toContainText("Move left");
  await expect(units.last()).toContainText("X -60% · Y 18%");
  await expect(units.last().locator(".pad-field i")).toHaveCSS("left", /.+px/);
  await input(page, [null, pad(), pad()]);
  await expect(check.locator("[data-held]")).toHaveCount(0);
  await expect(units.first()).toContainText("6 of 6 tested");
  await expect(units.last()).toContainText("0 of 6 tested");
  await input(page, [null, null, pad()]);
  await expect(units).toHaveCount(1);
  await input(page, [null, pad(), pad()]);
  await expect(check.locator("[data-seen]")).toHaveCount(0);
  await check.getByRole("button", { name: "Close" }).click();
  await expect(units).toHaveCount(0);
  const stopped = await reads();
  await page.clock.runFor(600);
  expect(await reads()).toBe(stopped);
  await noErrors(page);
});

test("Controller check requires a single uninterrupted Back hold after a release", async ({ page }) => {
  await setup(page);
  const back = pad([1]);
  const check = page.locator("#pad-check");
  await input(page, [back, pad()]);
  await page.click("#test-pad");
  await page.clock.runFor(2300);
  await expect(check).toBeVisible();
  await input(page, [pad(), pad()]);
  await input(page, [back, pad()], 1600);
  await input(page, [pad(), back], 1600);
  await expect(check).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new Event("blur")));
  await page.clock.runFor(2300);
  await expect(check).toBeVisible();
  await page.evaluate(() => Object.defineProperty(document, "hidden", { value: true, configurable: true }));
  await page.clock.runFor(500);
  await expect(check).toContainText("Return to this tab");
  const reads = await page.evaluate(() => window.reads);
  await page.clock.runFor(500);
  expect(await page.evaluate(() => window.reads)).toBe(reads);
  await page.evaluate(() => { delete document.hidden; });
  await input(page, [pad(), back], 2300);
  await expect(check).toBeVisible();
  await input(page, [pad(), pad()]);
  await input(page, [pad(), back], 2200);
  await expect(check).toBeHidden();
  await noErrors(page);
});

test("Controller check isolates TV navigation and ignores held buttons on return", async ({ page }) => {
  await setup(page);
  const check = page.locator("#pad-check");
  await page.click("#television");
  await page.locator("#test-pad").press("Enter");
  await input(page, [pad([0])], 900);
  await expect(check).toBeVisible();
  await expect(check).toContainText("1 of 6 tested");
  await page.keyboard.press("Escape");
  await page.clock.runFor(800);
  await expect(check).toBeHidden();
  await expect(page.locator("#test-pad")).toBeFocused();
  await input(page, [pad()]);
  await input(page, [pad([0])]);
  await expect(check).toBeVisible();
  await input(page, [pad([1])], 3100);
  await expect(check).toBeHidden();
  await expect(page.locator("#television")).toHaveAttribute("aria-pressed", "true");
  await noErrors(page);
});

for (const language of ["en", "de", "es", "fr"]) {
  test(`Controller check fits a small phone in ${language}`, async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 568 });
    await setup(page, language);
    await page.click("#test-pad");
    await input(page, [pad([0], [1, -1]), pad([15])]);
    const check = page.locator("#pad-check");
    await expect(check.locator(".pad-unit")).toHaveCount(2);
    expect(await check.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
    const lines = await check.getByRole("button").evaluate(button => {
      const label = document.createRange();
      label.selectNodeContents(button);
      return label.getClientRects().length;
    });
    expect(lines).toBe(1);
    await expect(check).toHaveAccessibleName(await page.locator("#test-pad").innerText());
    await page.keyboard.press("Escape");
    await expect(check).toBeHidden();
    await noErrors(page);
  });
}
