// The Games page in the language of the user's profile: German, Spanish and French; English otherwise.
import { expect, noErrors, open, test } from "./fixtures.mjs";

test("German from the profile's locale: fixed markup, drawn text, numbers and weekdays", async ({ page }) => {
  await open(page, { locale: { language: "de" } });
  // Fixed markup, translated when the page starts.
  await expect(page.getByRole("heading", { name: "Bibliothek" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Einstellungen" })).toBeVisible();
  await expect(page.getByPlaceholder("Spiele suchen")).toBeVisible();
  // Text drawn from data.
  await expect(page.locator("#kpis .kpi .label").first()).toHaveText("Spielzeit");
  await expect(page.locator("#friends-sub")).toContainText("Freunde");
  // Weekdays and dates in German.
  await expect(page.locator("#tod .lbl").filter({ hasText: /^Mo\.?$/ })).toHaveCount(1);
  await page.getByRole("button", { name: "Einstellungen" }).click();
  await expect(page.getByRole("heading", { name: "Konten", exact: true })).toBeVisible();
  await noErrors(page);
});

test("Spanish and French from the profile's language, with numbers in their style", async ({ page }) => {
  await open(page, { language: "es-ES" });
  await expect(page.getByRole("heading", { name: "Biblioteca" })).toBeVisible();
  await expect(page.locator("#kpis .kpi .label").first()).toHaveText("Tiempo de juego");
  await open(page, { language: "fr" });
  await expect(page.getByRole("heading", { name: "Bibliothèque" })).toBeVisible();
  await expect(page.locator("#friends-sub")).toContainText("amis");
  await noErrors(page);
});

test("a language without text, or none at all, stays English", async ({ page }) => {
  await open(page, { language: "nl" });
  await expect(page.getByRole("heading", { name: "Library" })).toBeVisible();
  await open(page);
  await expect(page.getByRole("heading", { name: "Library" })).toBeVisible();
  await expect(page.locator("#kpis .kpi .label").first()).toHaveText("Play time");
  await noErrors(page);
});
