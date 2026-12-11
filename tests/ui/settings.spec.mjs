// Settings: every account with its picture and sync state, picking or uploading a picture, and the import.
import { data, DEMO, expect, noErrors, open, test } from "./fixtures.mjs";

const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==",
  "base64",
);
const pic = (colour) =>
  `data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 8 8'><circle cx='4' cy='4' r='4' fill='%23${colour}'/></svg>`;
const STEAM_PIC = pic("338ced");
const XBOX_PIC = pic("0aac23");
const profile = (platform, extra) => ({
  platform,
  name: "PlayerOne",
  score: null,
  avatar_url: null,
  own_avatar_url: null,
  avatar: null,
  ...extra,
});
const PROFILES = {
  steam: profile("steam", { avatar_url: STEAM_PIC, own_avatar_url: STEAM_PIC }),
  xbox: profile("xbox", { name: "Ledger Tester", avatar_url: XBOX_PIC, own_avatar_url: XBOX_PIC, score: 1200 }),
  epic: profile("epic"),
};
const withProfiles = (edit) =>
  data((d) => {
    d.summary.configured = { steam: true, xbox: true, epic: true, psn: true };
    d.summary.profiles = structuredClone(PROFILES);
    d.summary.status = {
      steam_presence: { ok: true, last_ok: DEMO.generated_at - 120 },
      xbox_presence: { ok: false, error: "OpenXBL down" },
      epic: { ok: null },
    };
    edit?.(d);
  });

const dialog = (page) => page.locator("#settings");
const row = (page, platform) =>
  dialog(page)
    .locator(".account")
    .filter({ has: page.locator(`.badge.${platform}`) });
const calls = (page, kind) => page.evaluate((k) => window.calls.filter((c) => c.type === `game_ledger/${k}`), kind);
const openSettings = async (page) => {
  await page.getByRole("button", { name: "Settings" }).click();
  await expect(dialog(page)).toBeVisible();
};

test("every account with its picture, name and sync state", async ({ page }) => {
  await open(page, { data: withProfiles() });
  await openSettings(page);
  await expect(dialog(page).getByRole("heading", { name: "Settings" })).toBeVisible();
  await expect(dialog(page).locator(".account")).toHaveCount(4);
  // Set up, with no profile yet: the platform's name.
  await expect(row(page, "psn").locator("b")).toHaveText("PlayStation");
  await expect(row(page, "steam")).toContainText("Synced 2 min ago");
  await expect(row(page, "xbox")).toContainText("Ledger Tester");
  await expect(row(page, "xbox").locator("small")).toHaveText("Sync issue: OpenXBL down");
  await expect(row(page, "xbox").locator("small")).toHaveClass("err");
  await expect(row(page, "epic")).toContainText("Waiting for first sync");
  await expect(row(page, "epic").locator(".ph")).toHaveCount(1);
  // Epic has no picture of its own: it can borrow Steam's or Xbox's.
  const pick = row(page, "epic").getByLabel("Picture for Epic", { exact: true });
  await expect(pick.locator("option")).toHaveText(["No picture", "Steam's picture", "Xbox's picture"]);
  await expect(row(page, "steam").getByLabel("Picture for Steam", { exact: true }).locator("option")).toHaveText([
    "Its own picture",
    "Xbox's picture",
  ]);
  await expect(dialog(page).getByRole("link", { name: /Devices & services/ })).toHaveAttribute(
    "href",
    "/config/integrations/integration/game_ledger",
  );
  await dialog(page).getByRole("button", { name: "Done" }).click();
  await expect(dialog(page)).toBeHidden();
  await noErrors(page);
});

test("borrowing another account's picture, and going back to its own", async ({ page }) => {
  const borrowed = { ...PROFILES, epic: { ...PROFILES.epic, avatar_url: XBOX_PIC, avatar: "xbox" } };
  await open(page, { data: withProfiles((d) => (d.set_avatar = { profiles: borrowed })) });
  await openSettings(page);
  await row(page, "epic").getByLabel("Picture for Epic", { exact: true }).selectOption("xbox");
  await expect(dialog(page).getByRole("status").first()).toHaveText("Picture saved.");
  expect((await calls(page, "set_avatar")).at(-1)).toMatchObject({ platform: "epic", use: "xbox" });
  await expect(row(page, "epic").locator(".account-pic img")).toHaveAttribute("src", XBOX_PIC);
  await expect(row(page, "epic").getByLabel("Picture for Epic", { exact: true })).toHaveValue("xbox");
  // The page's profile strip follows.
  await expect(page.locator("#hero .prof", { hasText: "PlayerOne" }).last().locator("img")).toHaveAttribute(
    "src",
    XBOX_PIC,
  );
  await row(page, "epic").getByLabel("Picture for Epic", { exact: true }).selectOption("own");
  const last = (await calls(page, "set_avatar")).at(-1);
  expect(last.platform).toBe("epic");
  expect(last.use).toBeUndefined();
  await noErrors(page);
});

test("uploading a picture sends a small square image", async ({ page }) => {
  const uploaded = { ...PROFILES, epic: { ...PROFILES.epic, avatar_url: STEAM_PIC, avatar: "upload" } };
  await open(page, { data: withProfiles((d) => (d.set_avatar = { profiles: uploaded })) });
  await openSettings(page);
  const file = row(page, "epic").locator("input[type=file]");
  await row(page, "epic").getByRole("button", { name: "Upload a picture for Epic" }).click();
  await file.setInputFiles({ name: "me.png", mimeType: "image/png", buffer: PNG });
  await expect(dialog(page).getByRole("status").first()).toHaveText("Picture saved.");
  const sent = (await calls(page, "set_avatar")).at(-1);
  expect(sent.platform).toBe("epic");
  expect(sent.image).toMatch(/^data:image\/webp;base64,/);
  const size = await page.evaluate(
    (src) =>
      new Promise((done) => {
        const i = new Image();
        i.onload = () => done([i.naturalWidth, i.naturalHeight]);
        i.src = src;
      }),
    sent.image,
  );
  expect(size).toEqual([256, 256]);
  // Now uploaded: the choice says so, and choosing it again changes nothing.
  const pick = row(page, "epic").getByLabel("Picture for Epic", { exact: true });
  await expect(pick).toHaveValue("upload");
  const before = (await calls(page, "set_avatar")).length;
  await pick.selectOption("upload");
  expect((await calls(page, "set_avatar")).length).toBe(before);
  await file.setInputFiles([]); // nothing picked
  expect((await calls(page, "set_avatar")).length).toBe(before);
  await noErrors(page);
});

test("pictures that cannot be used say why", async ({ page }) => {
  await open(page, {
    data: withProfiles(),
    fail: { set_avatar: { code: "unauthorized", message: "Only this player" } },
  });
  await openSettings(page);
  const status = dialog(page).getByRole("status").first();
  const file = row(page, "steam").locator("input[type=file]");
  await file.setInputFiles({ name: "me.gif", mimeType: "image/gif", buffer: Buffer.from("GIF89a") });
  await expect(status).toHaveText("Pick a PNG, JPEG or WebP picture.");
  // A browser that cannot encode WebP sends PNG; one that is too large is refused before sending.
  await page.evaluate(() => {
    const real = HTMLCanvasElement.prototype.toDataURL;
    HTMLCanvasElement.prototype.toDataURL = function (type, q) {
      return type === "image/webp" ? "data:image/png;base64,x" : real.call(this, type, q);
    };
  });
  await file.setInputFiles({ name: "me.png", mimeType: "image/png", buffer: PNG });
  await expect(status).toHaveText("Not saved: Only this player");
  expect((await calls(page, "set_avatar")).at(-1).image).toMatch(/^data:image\/png;base64,iVBOR/);
  await page.evaluate(() => {
    HTMLCanvasElement.prototype.toDataURL = () => "data:image/png;base64," + "A".repeat(200001);
  });
  await file.setInputFiles({ name: "me.png", mimeType: "image/png", buffer: PNG });
  await expect(status).toHaveText("That picture is too detailed to store; try a simpler one.");
  await noErrors(page);
});

test("a picture that does not load, and no accounts at all", async ({ page }) => {
  const broken = { ...PROFILES, steam: { ...PROFILES.steam, avatar_url: "https://example.invalid/missing.png" } };
  await open(page, { data: withProfiles((d) => (d.summary.profiles = broken)) });
  await openSettings(page);
  await expect(row(page, "steam").locator(".account-pic .ph")).toHaveCount(1);
  await dialog(page).getByRole("button", { name: "Close" }).click();

  await open(page, { data: data((d) => ((d.summary.configured = {}), (d.summary.profiles = {}))) });
  await openSettings(page);
  await expect(dialog(page)).toContainText("No accounts yet.");
  await noErrors(page);
});
