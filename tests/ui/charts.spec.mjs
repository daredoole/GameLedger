import { expect, noErrors, open, test } from "./fixtures.mjs";

const daily = '[data-section="daily"]';
const pos = frame => frame.evaluate(el => (el.scrollLeft + el.clientWidth / 2) / el.scrollWidth);

test("zoom, drag, expand and close keep the same part of the history in view", async ({ page }) => {
  await open(page);
  const panel = page.locator(daily);
  const frame = panel.locator(".plot-frame");
  const expand = panel.getByRole("button", { name: "Expand chart" });
  await panel.getByRole("button", { name: "Zoom in" }).click();
  await expect(panel.locator(".reset")).toHaveText("2×");
  await expect(panel.locator(".plot-axis")).toBeVisible();
  const before = await pos(frame);
  const { x, y, width } = await frame.boundingBox();
  await page.mouse.move(x + width / 2, y + 85);
  await page.mouse.down();
  await page.mouse.move(x + width / 2 - 100, y + 85, { steps: 4 });
  await page.mouse.up();
  const after = await pos(frame);
  expect(after).toBeGreaterThan(before + .05);
  await expand.click();
  const dlg = page.getByRole("dialog", { name: "Play time" });
  await expect(dlg).toBeVisible();
  await expect.poll(() => pos(dlg.locator(".plot-frame"))).toBeCloseTo(after, 2);
  await expect(dlg.locator("#daily svg")).not.toHaveAttribute("height", "240");
  await dlg.getByRole("button", { name: "Collapse chart" }).click();
  await expect(expand).toBeFocused();
  expect(await pos(frame)).toBeCloseTo(after, 2);
  const pan = panel.getByRole("slider", { name: "Pan chart" });
  await pan.press("Home");
  await expect.poll(() => frame.evaluate(el => el.scrollLeft)).toBe(0);
  await pan.press("End");
  await expect.poll(() => pos(frame)).toBeCloseTo(.75, 2);
  await panel.getByRole("button", { name: "Reset zoom" }).click();
  await expect(pan).toBeHidden();
  await expect(panel.locator(".reset")).toHaveText("1×");
  await expect(panel.locator(".minus")).toBeDisabled();
  await expect(page.locator('#f-range [aria-pressed=true]')).toHaveText("30D");
  await noErrors(page);
});

test("chart shortcuts and double click work independently and leave browser shortcuts alone", async ({ page }) => {
  await open(page);
  const panel = page.locator('[data-section="achievements"]');
  const frame = panel.locator(".plot-frame");
  const level = panel.locator(".reset");
  await frame.press("-");
  await frame.press("0");
  await frame.press("Alt+=");
  await frame.press("Escape");
  await expect(level).toHaveText("1×");
  await frame.press("+");
  await frame.press("=");
  await frame.press("=");
  await frame.press("=");
  await expect(level).toHaveText("8×");
  await expect(panel.locator(".plus")).toBeDisabled();
  await frame.dblclick();
  await expect(level).toHaveText("1×");
  await frame.dblclick();
  await expect(level).toHaveText("2×");
  await panel.locator(".minus").click();
  await frame.press("=");
  await frame.press("-");
  await frame.press("=");
  await frame.press("0");
  await expect(level).toHaveText("1×");
  await expect(page.locator(daily + " .reset")).toHaveText("1×");
  await noErrors(page);
});

test("chart controls adapt to narrow touch screens and reduced motion", async ({ page }) => {
  await page.setViewportSize({width: 360, height: 810});
  await page.emulateMedia({reducedMotion: "reduce"});
  await open(page);
  for (const id of ["daily", "achchart", "heat", "tod"]) {
    const plot = page.locator(".plot").filter({has:page.locator("#"+id)});
    const frame = plot.locator(".plot-frame");
    await plot.locator(".plus").click();
    await expect(plot.locator(".reset")).toHaveText("2×");
    expect(await frame.evaluate(el => el.scrollWidth > el.clientWidth)).toBe(true);
    await plot.locator(".expand").click();
    await expect(page.locator("#plot-view")).toHaveCSS("animation-name","none");
    await expect(page.locator("#plot-view #"+id)).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator(".sections #"+id)).toBeVisible();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBe(360);
  }
  await page.locator("#library .tile").first().click();
  await page.locator("#modal .mini .plus").click();
  await page.locator("#modal .mini .expand").click();
  await expect(page.locator("#plot-view .mini .reset")).toHaveText("2×");
  await page.mouse.click(2,2);
  await expect(page.locator("#modal .mini .expand")).toBeFocused();
  await expect(page.locator("#modal")).toBeVisible();
  await noErrors(page);
});

test.describe("touch input", () => {
  test.use({hasTouch:true});
  test("tap for values and tap away to dismiss", async ({page})=>{
    await open(page);
    await page.locator("#daily .bar-hit").nth(10).tap();
    await expect(page.locator("#tip")).toBeVisible();
    await expect(page.locator("#tip")).toContainText("Steam");
    await page.locator(daily+" h3").tap();
    await expect(page.locator("#tip")).toBeHidden();
    await noErrors(page);
  });
});
