import { readFile } from "node:fs/promises";

import { expect, type Page, test } from "@playwright/test";

import { signUpAsNewUser } from "./accounts";
import {
  bar,
  button,
  clickBefore,
  expectSaved as saved,
  openDownloads,
  openTranscript,
  paragraph,
  rewrite,
  speaker,
  speakerName,
  talk,
} from "./transcripts";

// The test engine always "hears" two people who take turns: paragraphs 0 and 2, and 1 and 3.
const nameField = (page: Page) => page.getByRole("textbox", { name: "Speaker's name" });

const openWindow = async (page: Page, index: number) =>
  speaker(page, index).selectOption(`Rename ${await speakerName(page, index).textContent()}…`);

/** Gives the speaker above this paragraph another name. */
async function rename(page: Page, index: number, name: string) {
  await openWindow(page, index);
  await nameField(page).fill(name);
  await button(page, "Save name").click();
}

test.beforeEach(async ({ page, request }) => {
  test.setTimeout(120_000);
  await signUpAsNewUser(page, request);
});

test("a user names the speakers and finds the names in the download", async ({ page }) => {
  await openTranscript(page, "talk.wav", talk(20));
  await rename(page, 0, "  Anna   Berg ");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(paragraph(page, 0)).toContainText("0:00");
  await expect(speakerName(page, 0)).toHaveText("Anna Berg");
  await expect(speakerName(page, 1)).toHaveText("Speaker 2");
  await expect(speakerName(page, 2)).toHaveText("Anna Berg");
  await saved(page);
  await expect(speaker(page, 0)).toBeFocused();

  await rename(page, 1, "anna berg");
  await expect(page.getByRole("dialog")).toContainText("Another speaker already has this name.");
  await nameField(page).fill(" ");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toContainText("Please enter a name.");
  await nameField(page).fill("Tom & <Jerry>");
  await page.keyboard.press("Enter");
  await saved(page);

  const file = page.waitForEvent("download");
  await openDownloads(page);
  await button(page, "Text").click();
  const text = await readFile(await (await file).path(), "utf8");
  expect(text).toContain("Anna Berg  0:00\nThis is a test transcript");
  expect(text).toContain("Tom & <Jerry>  0:04\nIt lets us try");
  expect(text).not.toContain("Speaker");

  await page.reload();
  await expect(speakerName(page, 2)).toHaveText("Anna Berg");
  await expect(speakerName(page, 3)).toHaveText("Tom & <Jerry>");
});

test("names and corrections are undone in order, and restored together", async ({ page }) => {
  await openTranscript(page, "talk.wav", talk(20));
  await rename(page, 0, "Anna");
  await rewrite(page, 0, "Corrected.");
  await rename(page, 0, "Hannah"); // before the text had time to be saved
  await saved(page);

  await button(page, "Undo").click();
  await expect(speakerName(page, 2)).toHaveText("Anna");
  await expect(paragraph(page, 0).locator("p")).toHaveText("Corrected.");
  await button(page, "Undo").click();
  await expect(paragraph(page, 0).locator("p")).toHaveText(/^This is a test/);
  await button(page, "Undo").click();
  await expect(speakerName(page, 2)).toHaveText("Speaker 1");
  await expect(button(page, "Undo")).toHaveAttribute("aria-disabled", "true");
  await button(page, "Redo").click();
  await button(page, "Redo").click();
  await saved(page);
  await page.reload();
  await expect(speakerName(page, 2)).toHaveText("Anna");
  await expect(paragraph(page, 0)).toContainText("Corrected.");

  await button(page, "Restore original").click();
  await button(page, "Restore").click();
  await expect(speakerName(page, 2)).toHaveText("Speaker 1");
  await page.reload();
  await expect(speakerName(page, 2)).toHaveText("Speaker 1");
  await expect(paragraph(page, 0)).toContainText("This is a test");
});

test("a single speaker is shown once they have a name", async ({ page }) => {
  await openTranscript(page, "short.wav", talk(3));
  await expect(paragraph(page, 0)).toContainText("0:00");
  await expect(speakerName(page, 0)).toHaveText("Speaker");
  await rename(page, 0, "Anna");
  await saved(page);
  await expect(speakerName(page, 0)).toHaveText("Anna");
});

test("speakers can be named with the keyboard only", async ({ page }) => {
  await openTranscript(page, "talk.wav", talk(20));
  await clickBefore(page, 12); // in the second paragraph
  await button(page, "Change speaker").focus();
  await page.keyboard.press("Enter");
  await expect(speaker(page, 1)).toBeFocused();
  await openWindow(page, 1); // the browser's own list cannot be reached from a test
  await expect(nameField(page)).toBeFocused();
  await page.keyboard.type("David"); // replaces the old name, which is selected
  await page.keyboard.press("Enter");
  await expect(speakerName(page, 3)).toHaveText("David");
  await saved(page);
  await expect(speaker(page, 1)).toBeFocused();
});

test("someone new can be named before anything is saved", async ({ page }) => {
  await openTranscript(page, "talk.wav", talk(20));
  await speaker(page, 2).selectOption("New speaker");
  await rename(page, 2, "Maria");
  await saved(page);
  await page.reload();
  await expect(speakerName(page, 2)).toHaveText("Maria");
  await expect(speakerName(page, 0)).toHaveText("Speaker 1");
});

test("two tabs keep the names of different speakers, and the first of the same", async ({
  page,
  context,
}) => {
  await openTranscript(page, "talk.wav", talk(20));
  const other = await context.newPage();
  await other.goto(page.url());
  await rename(page, 0, "Anna");
  await saved(page);

  await rename(other, 1, "David");
  await saved(other);
  await expect(speakerName(other, 0)).toHaveText("Anna");

  await rename(page, 1, "Daniel");
  await expect(bar(page)).toContainText("so this was not saved: “Daniel”.");
  await expect(speakerName(page, 1)).toHaveText("David");
  await rename(page, 1, "Daniel");
  await saved(page);
  await page.reload();
  await expect(speakerName(page, 0)).toHaveText("Anna");
  await expect(speakerName(page, 1)).toHaveText("Daniel");
});

test("a name survives a lost connection and a lost answer", async ({ page, context }) => {
  await openTranscript(page, "talk.wav", talk(20));
  await context.setOffline(true);
  await rename(page, 0, "Anna");
  await expect(bar(page)).toContainText("Not saved.");
  await expect(speakerName(page, 2)).toHaveText("Anna");
  await context.setOffline(false);
  await saved(page);

  let isLost = false;
  await page.route("**/files/*", async (route) => {
    if (isLost || !route.request().postData()?.includes("Dav")) return route.fallback();
    isLost = true;
    await route.fetch(); // it arrives and is stored
    await route.abort();
  });
  await rename(page, 1, "Dav");
  await expect(bar(page)).toContainText("Not saved.");
  await rename(page, 1, "David");
  await saved(page);
  await expect(bar(page)).not.toContainText("Another tab");
  await page.reload();
  await expect(speakerName(page, 0)).toHaveText("Anna");
  await expect(speakerName(page, 1)).toHaveText("David");
});

test("only the name that clashes with another tab is given up", async ({ page, context }) => {
  await openTranscript(page, "talk.wav", talk(20));
  const other = await context.newPage();
  await other.goto(page.url());
  // Only this tab loses its connection.
  await page.route("**/files/*", (route) =>
    route.request().method() === "POST" ? route.abort() : route.fallback(),
  );
  await rename(page, 0, "Anna");
  await rename(page, 1, "David");
  await expect(bar(page)).toContainText("Not saved.");
  await rename(other, 0, "Hannah");
  await saved(other);

  await page.unroute("**/files/*");
  await expect(bar(page)).toContainText("so this was not saved: “Anna”.", { timeout: 40_000 });
  await expect(bar(page)).not.toContainText("reach the service");
  await expect(speakerName(page, 0)).toHaveText("Hannah");
  await page.reload();
  await expect(speakerName(page, 0)).toHaveText("Hannah");
  await expect(speakerName(page, 1)).toHaveText("David");
});

test("a name given while another is being saved does not replace that of another tab", async ({
  page,
  context,
}) => {
  await openTranscript(page, "talk.wav", talk(20));
  const other = await context.newPage();
  await other.goto(page.url());
  await rename(other, 1, "Bob");
  await saved(other);

  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/files/*", async (route) => {
    if (route.request().method() === "POST") await held;
    await route.fallback();
  });
  await rename(page, 0, "Anna");
  await rename(page, 1, "Carl");
  release();

  await expect(bar(page)).toContainText("so this was not saved: “Carl”.");
  await page.reload();
  await expect(speakerName(page, 0)).toHaveText("Anna");
  await expect(speakerName(page, 1)).toHaveText("Bob");
});

test("a name that arrives from another tab while the window is open is not replaced", async ({
  page,
  context,
}) => {
  await openTranscript(page, "talk.wav", talk(20));
  const other = await context.newPage();
  await other.goto(page.url());
  await rename(other, 1, "Bob");
  await saved(other);

  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/files/*", async (route) => {
    if (route.request().method() === "POST") await held;
    await route.fallback();
  });
  await rename(page, 0, "Anna");
  await openWindow(page, 1);
  await nameField(page).fill("Carl");
  release();
  await expect(speakerName(page, 1)).toHaveText("Bob"); // behind the window
  await button(page, "Save name").click();

  await expect(bar(page)).toContainText("so this was not saved: “Carl”.");
  await page.reload();
  await expect(speakerName(page, 0)).toHaveText("Anna");
  await expect(speakerName(page, 1)).toHaveText("Bob");
});
