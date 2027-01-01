import { type Browser, expect, type Page, test } from "@playwright/test";

import { newEmail, signUpAsNewUser } from "./accounts";
import {
  button,
  expectSaved,
  openDownloads,
  openTranscript,
  player,
  rewrite,
  speaker,
  talk,
  text,
} from "./transcripts";

const FIRST = "This is a test transcript, not what was really said.";

const lines = (page: Page) => text(page).locator(".turn p");
const shareWindow = (page: Page) => page.getByRole("dialog", { name: "Share this file" });
const sharedRow = (page: Page) => page.getByRole("row", { name: /talk\.wav/ });

async function share(page: Page, email: string, role = "Listen and read") {
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel(role).check();
  await button(page, "Share file").click();
}

let guest: Page;
let guestEmail: string;
let ownerEmail: string;

/** Somebody else, on another computer. */
async function openGuest(browser: Browser) {
  return (await browser.newContext()).newPage();
}

test.beforeEach(async ({ page, browser, request }) => {
  test.setTimeout(150_000);
  ownerEmail = await signUpAsNewUser(page, request);
  await openTranscript(page, "talk.wav", talk(6));
  guest = await openGuest(browser);
  guestEmail = await signUpAsNewUser(guest, request);
});

test.afterEach(() => guest.context().close());

test("a viewer can listen and read, and nothing else", async ({ page }) => {
  await guest.goto(page.url());
  await expect(guest.getByRole("heading", { name: "File not found" })).toBeVisible();

  await button(page, "Share").click();
  await expect(shareWindow(page)).toContainText("People will see it as talk.wav.");
  await expect(shareWindow(page)).toContainText("Only you.");
  await share(page, guestEmail);
  await expect(shareWindow(page).getByRole("status")).toHaveText(`Shared with ${guestEmail}.`);
  await expect(page.getByLabel(`What ${guestEmail} can do`)).toHaveValue("viewer");

  await guest.goto("/files");
  await expect(guest.getByRole("heading", { name: "Shared with me" })).toBeVisible();
  await expect(sharedRow(guest)).toContainText(ownerEmail);
  await expect(sharedRow(guest)).toContainText("Read");
  await guest.getByRole("link", { name: "talk.wav" }).click();
  await expect(guest.getByText(`Shared with you by ${ownerEmail}. You can read it.`)).toBeVisible();
  await expect(lines(guest).first()).toHaveText(FIRST);
  await player(guest).evaluate((audio: HTMLAudioElement) => {
    audio.muted = true;
    return audio.play();
  });
  await expect
    .poll(() => player(guest).evaluate((audio: HTMLAudioElement) => audio.currentTime))
    .toBeGreaterThan(0.5);

  await expect(text(guest)).toHaveAttribute("aria-readonly", "true");
  await expect(text(guest)).not.toBeEditable();
  await expect(speaker(guest, 0)).toBeDisabled();
  await lines(guest).first().click();
  await guest.keyboard.type("Changed");
  await expect(lines(guest).first()).toHaveText(FIRST);
  for (const name of ["Undo", "Download", "Restore original", "Share", "Rename", "Delete talk.wav"]) {
    await expect(button(guest, name)).toHaveCount(0);
  }
  await expect(guest.getByText("Original file")).toHaveCount(0);
  await guest.keyboard.press("Control+f");
  await guest.getByRole("textbox", { name: "Find" }).fill("every");
  await expect(guest.getByRole("search").getByRole("status")).toHaveText("1 of 1");
  await expect(guest.getByLabel("Replace with")).toHaveCount(0);
  await guest.keyboard.press("Escape");
  await expect(text(guest)).toBeFocused();

  await guest.setViewportSize({ width: 320, height: 700 }); // a small phone
  const isTooWide = () => document.documentElement.scrollWidth > window.innerWidth;
  expect(await guest.evaluate(isTooWide)).toBe(false);
  await guest.goto("/files");
  await expect(sharedRow(guest)).toBeVisible();
  expect(await guest.evaluate(isTooWide)).toBe(false);
  await page.reload();
  await expect(lines(page).first()).toHaveText(FIRST);
});

test("a changed role counts at once, and access can be given back", async ({ page }) => {
  const role = page.getByLabel(`What ${guestEmail} can do`);
  const status = shareWindow(page).getByRole("status");
  await button(page, "Share").click();
  await share(page, guestEmail, "Also correct the text and download it");
  await expect(role).toHaveValue("editor");
  await guest.goto(page.url());
  await rewrite(guest, 0, "First correction.");
  await expectSaved(guest);

  await role.focus();
  await role.selectOption("Can read");
  await expect(status).toHaveText(`Changed for ${guestEmail}.`);
  await expect(role).toBeFocused();
  await rewrite(guest, 0, "Not allowed any more.");
  await expect(guest.getByText("The owner of this file has not allowed you to do this.")).toBeVisible();
  // By link, so that the tab remembers what was typed.
  const comeBack = async () => {
    await guest.getByRole("link", { name: "All files" }).click();
    await guest.getByRole("link", { name: "talk.wav" }).click();
  };
  await comeBack();
  await expect(guest.getByText("You can read it.")).toBeVisible();
  await expect(lines(guest).first()).toHaveText("First correction.");

  await role.selectOption("Can edit");
  await expect(status).toHaveText(`Changed for ${guestEmail}.`);
  await comeBack();
  await expect(guest.getByText("You can read and correct it.")).toBeVisible();
  await button(page, `Remove ${guestEmail}`).click();
  await expect(shareWindow(page)).toContainText("Only you.");
  await rewrite(guest, 0, "Without access.");
  await expect(guest.getByText("is no longer shared with you")).toBeVisible();
  await share(page, guestEmail, "Also correct the text and download it");
  await expect(status).toHaveText(`Shared with ${guestEmail}.`);
  await comeBack();
  await expect(lines(guest).first()).toHaveText("First correction.");
  await rewrite(guest, 0, "Second correction.");
  await expectSaved(guest);
  await page.reload();
  await expect(lines(page).first()).toHaveText("Second correction.");
});

test("an editor corrects the text until access is taken away", async ({ page }) => {
  await button(page, "Share").click();
  await share(page, guestEmail);
  await page.getByLabel(`What ${guestEmail} can do`).selectOption("Can edit");
  await expect(shareWindow(page).getByRole("status")).toHaveText(`Changed for ${guestEmail}.`);

  await guest.goto(page.url());
  await expect(guest.getByText("You can read and correct it.")).toBeVisible();
  await rewrite(guest, 0, "Corrected by a guest.");
  await expectSaved(guest);
  await expect(button(guest, "Restore original")).toHaveCount(0);
  await openDownloads(guest);
  await expect(guest.getByRole("link", { name: "Download recording" })).toHaveCount(0);
  const file = guest.waitForEvent("download");
  await button(guest, "Text").click();
  expect((await file).suggestedFilename()).toBe("talk.txt");

  await page.reload();
  await expect(lines(page).first()).toHaveText("Corrected by a guest.");
  await button(page, "Share").click();
  await button(page, `Remove ${guestEmail}`).click();
  await expect(shareWindow(page)).toContainText("Only you.");
  await expect(page.getByRole("heading", { name: "People with access" })).toBeFocused();

  await rewrite(guest, 0, "Too late.");
  await expect(guest.getByText("is no longer shared with you")).toBeVisible();
  // The link that the guest has runs out, and there is no new one.
  const recording = guest.getByRole("region", { name: "Recording" });
  await guest.route(/X-Amz-Signature=/, (route) => route.fulfill({ status: 403 }));
  await player(guest).evaluate((audio: HTMLAudioElement) => audio.load());
  await expect(recording.getByRole("alert")).toContainText("is no longer shared with you");
  await expect(player(guest)).toHaveCount(0);

  await page.reload();
  await expect(lines(page).first()).toHaveText("Corrected by a guest.");
  await page.getByRole("link", { name: /^History/ }).click();
  await expect(page.getByRole("heading", { name: "History" })).toBeVisible();
  await expect(page.getByRole("cell").filter({ hasText: /^(You|e2e-|Shared|Changed|Took|Corr)/ })).toHaveText(
    [
      ["You", `Took access away from ${guestEmail}`],
      [guestEmail, "Corrected the text"],
      ["You", `Changed for ${guestEmail}, who can now edit`],
      ["You", `Shared with ${guestEmail}, who can read`],
    ].flat(),
  );
  await guest.goto(page.url());
  await expect(guest.getByRole("heading", { name: "File not found" })).toBeVisible();
  await page.goBack();
  await guest.goBack();
  await guest.reload();
  await expect(guest.getByRole("heading", { name: "File not found" })).toBeVisible();
  await guest.goto("/files");
  await expect(guest.getByRole("heading", { name: "Shared with me" })).toHaveCount(0);
});

test("the share window explains mistakes and hides who has an account", async ({ page }) => {
  const unknown = newEmail();
  await button(page, "Share").click();
  await share(page, ownerEmail);
  await expect(shareWindow(page).getByRole("alert")).toContainText("This is your own address.");
  await page.getByLabel("Last day").fill("2020-01-01");
  await share(page, unknown);
  await expect(shareWindow(page).getByRole("alert")).toHaveText("Choose an end date in the future.");
  await expect(page.getByLabel("Email address")).toHaveValue(unknown); // nothing to type again

  const nextYear = new Date().getFullYear() + 1;
  await page.getByLabel("Last day").fill(`${nextYear}-03-05`);
  await share(page, unknown);
  await expect(shareWindow(page).getByRole("status")).toHaveText(`Shared with ${unknown}.`);
  await expect(shareWindow(page).getByRole("alert")).toHaveText("");
  await expect(shareWindow(page)).toContainText(`Until Mar 5, ${nextYear}, 11:59 PM`);
  await expect(page.getByLabel("Email address")).toHaveValue("");
  await share(page, unknown); // without a last day
  await expect(shareWindow(page).getByRole("status")).toHaveText(`Changed for ${unknown}.`);
  await expect(shareWindow(page)).not.toContainText("Until");

  await share(page, guestEmail); // somebody with an account looks the same
  await expect(shareWindow(page).getByRole("status")).toHaveText(`Shared with ${guestEmail}.`);
  const entries = shareWindow(page).getByRole("listitem");
  await expect(entries).toHaveCount(2);
  const seen = await entries.evaluateAll((items) => items.map((item) => item.outerHTML));
  expect(seen[1].replaceAll(guestEmail, unknown)).toBe(seen[0]);

  await page.setViewportSize({ width: 320, height: 700 }); // a small phone
  const isTooWide = (box: Element) => box.scrollWidth > box.clientWidth;
  expect(await shareWindow(page).evaluate(isTooWide)).toBe(false);
});
