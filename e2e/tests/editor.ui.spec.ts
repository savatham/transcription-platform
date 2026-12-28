import { readFile } from "node:fs/promises";

import { expect, type Page, test } from "@playwright/test";

import { signUpAsNewUser } from "./accounts";
import { openTranscript, play, position, talk, word } from "./transcripts";

// The test engine always "hears" the same sentences, with 0.4 seconds for every word.
const FIRST = "This is a test transcript, not what was really said.";
const SECOND = "It lets us try every step without paying for a real one.";

const box = (page: Page) => page.getByRole("textbox", { name: /^Speaker/ });
const bar = (page: Page) => page.getByRole("group", { name: "Editing" });
const paragraph = (page: Page, index: number) =>
  page.getByRole("list").getByRole("listitem").nth(index);
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });

const question = (page: Page) =>
  page.getByRole("alert").filter({ hasText: "changed in another tab" });

const startEditing = (page: Page) => button(page, "Edit text").click();

/** Opens the paragraph of this word and replaces its text. */
async function rewrite(page: Page, index: number, text: string) {
  await word(page, index).click();
  await box(page).fill(text);
}

test.beforeEach(async ({ page, request }) => {
  test.setTimeout(120_000);
  await signUpAsNewUser(page, request);
  await openTranscript(page, "talk.wav", talk(20));
});

test("a user corrects the text and it stays in time with the sound", async ({ page }) => {
  await startEditing(page);
  await word(page, 3).click();
  await expect(box(page)).toBeFocused();
  await expect(box(page)).toHaveValue(FIRST);
  expect(await position(page)).toBeCloseTo(1.2, 2); // to listen to that place
  await page.keyboard.type("careful ");
  await expect(bar(page)).toContainText("Saved");
  await expect(box(page)).toHaveValue(FIRST.replace("test", "careful test"));

  await box(page).fill("This is one test transcript, and not what was said.");
  await page.keyboard.press("Enter");
  await expect(word(page, 0)).toBeFocused();
  const times = [0, 0.4, 0.8, 1.2, 1.6, 1.8, 2, 2.4, 2.8, 3.6];
  for (const [index, start] of times.entries()) {
    await expect(word(page, index)).toHaveAttribute("data-start", `${start}`);
  }

  await button(page, "Done").click();
  await expect(bar(page)).toBeHidden();
  await word(page, 6).click();
  expect(await position(page)).toBeCloseTo(2, 2);
  await play(page);
  await page.waitForFunction(() => document.querySelector(".now")?.textContent === "was", null, {
    timeout: 5_000,
  });

  const file = page.waitForEvent("download");
  await button(page, "Text").click();
  const text = await readFile(await (await file).path(), "utf8");
  expect(text).toContain("This is one test transcript, and not what was said.");

  await page.reload();
  await expect(paragraph(page, 0)).toContainText("This is one test transcript, and not");
  await startEditing(page);
  await button(page, "Restore original").click();
  await button(page, "Keep my corrections").click();
  await expect(paragraph(page, 0)).toContainText("This is one test");
  await button(page, "Restore original").click();
  await button(page, "Restore").click();
  await expect(paragraph(page, 0)).toContainText(FIRST);
  await expect(button(page, "Restore original")).toHaveAttribute("aria-disabled", "true");
});

test("changes in several paragraphs can be undone and redone", async ({ page }) => {
  await startEditing(page);
  await rewrite(page, 0, "First change.");
  await word(page, 2).click(); // the first word of the second speaker
  await expect(box(page)).toHaveValue(SECOND);
  await box(page).fill("");
  await page.keyboard.press("Enter");
  await expect(paragraph(page, 1)).toContainText("(empty)");
  await expect(bar(page)).toContainText("Saved");

  await button(page, "Undo").click();
  await expect(paragraph(page, 1)).toContainText(SECOND);
  await word(page, 0).click();
  await page.keyboard.press("Control+z");
  await expect(box(page)).toHaveValue(FIRST);
  await expect(button(page, "Undo")).toHaveAttribute("aria-disabled", "true");
  await page.keyboard.press("Escape");
  await expect(word(page, 9)).toHaveAttribute("data-start", "3.6"); // its times are back too

  await page.keyboard.press("Control+Shift+z");
  await expect(paragraph(page, 0)).toContainText("First change.");
  await expect(word(page, 0)).toBeFocused();
  await page.keyboard.press("Control+y");
  await expect(paragraph(page, 1)).toContainText("(empty)");
  await button(page, "Done").click();
  await expect(page.getByText("(empty)")).toBeHidden();
  await expect(paragraph(page, 1)).toContainText("Each word has its own");
});

test("corrections survive a lost connection and leaving the page", async ({ page, context }) => {
  await startEditing(page);
  await context.setOffline(true);
  await rewrite(page, 0, "Typed without a connection.");
  await expect(bar(page)).toContainText("Not saved.");
  await page.keyboard.press("Enter");
  await rewrite(page, 1, "And another one.");
  await button(page, "Text").click();
  await expect(page.getByText("Your latest corrections are not saved yet")).toBeVisible();
  await expect(paragraph(page, 0)).toContainText("Typed without a connection.");

  await context.setOffline(false);
  await expect(bar(page)).toContainText("Saved");
  await expect(bar(page)).not.toContainText("Not saved");

  // Away and back before the last words had time to be saved.
  await box(page).fill("The very last words.");
  await page.getByRole("link", { name: "All files" }).click();
  await page.getByRole("link", { name: "talk.wav" }).click();
  await expect(paragraph(page, 1)).toContainText("The very last words.");
  await page.reload();
  await expect(paragraph(page, 0)).toContainText("Typed without a connection.");
  await expect(paragraph(page, 1)).toContainText("The very last words.");
});

test("an older tab asks before it replaces newer text", async ({ page, context }) => {
  const older = await context.newPage();
  await older.goto(page.url());
  await startEditing(older);
  await startEditing(page);
  await rewrite(page, 0, "From the first tab.");
  await expect(bar(page)).toContainText("Saved");

  await rewrite(older, 0, "From the older tab.");
  await expect(question(older)).toContainText("From the first tab.");
  await expect(bar(older)).toContainText("Not saved");
  await button(older, "Keep the other text").click();
  await expect(box(older)).toHaveValue("From the first tab.");
  await expect(bar(older)).toContainText("Saved");

  await box(older).fill("Both agree now.");
  await expect(bar(older)).toContainText("Saved");
  await box(page).fill("My own words.");
  await expect(question(page)).toContainText("Both agree now.");
  await button(page, "Keep my text").click();
  await expect(bar(page)).toContainText("Saved");
  await page.reload();
  await expect(paragraph(page, 0)).toContainText("My own words.");
});

test("undo does not remove what another tab has written", async ({ page, context }) => {
  await startEditing(page);
  await rewrite(page, 0, "From this tab.");
  await expect(bar(page)).toContainText("Saved");
  await page.keyboard.press("Enter");
  const other = await context.newPage();
  await other.goto(page.url());
  await startEditing(other);
  await rewrite(other, 0, "From the other tab.");
  await expect(bar(other)).toContainText("Saved");

  // Renaming loads the page's data again, with the text of the other tab.
  await page.getByLabel("Name", { exact: true }).fill("Interview");
  await button(page, "Rename").click();
  await expect(paragraph(page, 0)).toContainText("From the other tab.");
  await button(page, "Undo").click();
  await expect(button(page, "Undo")).toHaveAttribute("aria-disabled", "true");
  await page.reload();
  await expect(paragraph(page, 0)).toContainText("From the other tab.");
});

test("a lost answer is not mistaken for another tab", async ({ page }) => {
  await startEditing(page);
  let isLost = false;
  await page.route("**/files/*", async (route) => {
    if (isLost || !route.request().postData()?.includes("Half")) return route.fallback();
    isLost = true;
    await route.fetch(); // it arrives and is stored
    await route.abort();
  });
  await rewrite(page, 0, "Half a sentence");
  await expect(bar(page)).toContainText("Not saved.");
  await box(page).fill("Half a sentence, and the rest.");

  await expect(bar(page)).toContainText("Saved");
  await expect(bar(page)).not.toContainText("Not saved");
  await expect(question(page)).toBeHidden();
  await page.reload();
  await expect(paragraph(page, 0)).toContainText("Half a sentence, and the rest.");
});

test("the browser asks before unsaved text is lost", async ({ page, context }) => {
  const askedToLeave = async () => {
    const dialog = page.waitForEvent("dialog");
    await page.close({ runBeforeUnload: true });
    expect((await dialog).type()).toBe("beforeunload");
    await (await dialog).dismiss();
  };
  await startEditing(page);
  await rewrite(page, 0, "Just typed");
  await askedToLeave();

  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/files/*", async (route) => {
    if (route.request().method() === "POST") await held;
    await route.fallback();
  });
  const sent = page.waitForRequest((request) => !!request.postData()?.includes("On its way"));
  await box(page).fill("On its way");
  await sent;
  await askedToLeave();
  release();
  await expect(bar(page)).toContainText("Saved");

  // Signing out would lose it as well. "Cancel" keeps the user here.
  await context.setOffline(true);
  await box(page).fill("Not sent yet");
  page.once("dialog", (dialog) => void dialog.dismiss());
  await button(page, "Sign out").click();
  await expect(bar(page)).toContainText("Not saved.");
  await context.setOffline(false);
  await expect(bar(page)).not.toContainText("Not saved");
  await box(page).fill("The last words before signing out.");
  const saved = page.waitForRequest((request) => !!request.postData()?.includes("The last words"));
  await button(page, "Sign out").click();
  await saved;
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("a problem with one paragraph or with restoring loses nothing", async ({ page, context }) => {
  await startEditing(page);
  await word(page, 0).click();
  await box(page).evaluate((area) => area.removeAttribute("maxlength"));
  await box(page).fill("a ".repeat(10_001)); // longer than the API accepts
  await expect(bar(page)).toContainText("Not saved. Speaker 1 at 0:00:");
  await word(page, 2).click();
  await box(page).fill("This one is fine.");
  await page.keyboard.press("Enter");
  await expect(paragraph(page, 1).getByText("fine.", { exact: true })).toBeVisible();
  await button(page, "Undo").click();
  await button(page, "Undo").click();
  await expect(bar(page)).not.toContainText("Not saved");
  await expect(paragraph(page, 0)).toContainText(FIRST);

  await context.setOffline(true);
  await rewrite(page, 0, "Keep me.");
  await button(page, "Restore original").click();
  await button(page, "Restore").click();
  await expect(page.getByRole("dialog")).toContainText("We can't reach the service");
  await button(page, "Keep my corrections").click();
  await expect(box(page)).toHaveValue("Keep me.");
  await context.setOffline(false);
  await expect(bar(page)).toContainText("Saved");
  await page.reload();
  await expect(paragraph(page, 0)).toContainText("Keep me.");
});
