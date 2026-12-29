import { readFile } from "node:fs/promises";

import { expect, type Page, test } from "@playwright/test";

import { signUpAsNewUser } from "./accounts";
import { bar, button, openTranscript, paragraph, startEditing, talk, word } from "./transcripts";

// The test engine always "hears" two people who take turns: paragraphs 0 and 2, and 1 and 3.
const nameField = (page: Page) => page.getByRole("textbox", { name: "Speaker's name" });

/** Selects the speaker above this paragraph and gives them another name. */
async function rename(page: Page, index: number, name: string) {
  await paragraph(page, index).getByRole("button", { name: /, change name$|^Add speaker$/ }).click();
  await nameField(page).fill(name);
  await button(page, "Save name").click();
}

const saved = async (page: Page) => {
  await expect(bar(page)).toContainText("Saved");
  await expect(bar(page)).not.toContainText("Not saved");
};

test.beforeEach(async ({ page, request }) => {
  test.setTimeout(120_000);
  await signUpAsNewUser(page, request);
});

test("a user names the speakers and finds the names in the download", async ({ page }) => {
  await openTranscript(page, "talk.wav", talk(20));
  await startEditing(page);
  await rename(page, 0, "  Anna   Berg ");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(paragraph(page, 0)).toContainText("Anna Berg 0:00");
  await expect(paragraph(page, 1)).toContainText("Speaker 2");
  await expect(paragraph(page, 2)).toContainText("Anna Berg");
  await expect(paragraph(page, 0).getByRole("button", { name: "Anna Berg" })).toBeFocused();

  await rename(page, 1, "anna berg");
  await expect(page.getByRole("dialog")).toContainText("Another speaker already has this name.");
  await nameField(page).fill(" ");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toContainText("Please enter a name.");
  await nameField(page).fill("Tom & <Jerry>");
  await page.keyboard.press("Enter");
  await saved(page);
  await button(page, "Done").click();
  await expect(paragraph(page, 1).getByRole("button", { name: "Tom" })).toBeHidden();

  const file = page.waitForEvent("download");
  await button(page, "Text").click();
  const text = await readFile(await (await file).path(), "utf8");
  expect(text).toContain("Anna Berg  0:00\nThis is a test transcript");
  expect(text).toContain("Tom & <Jerry>  0:04\nIt lets us try");
  expect(text).not.toContain("Speaker");

  await page.reload();
  await expect(paragraph(page, 2)).toContainText("Anna Berg");
  await expect(paragraph(page, 3)).toContainText("Tom & <Jerry>");
});

test("names and corrections are undone in order, and restored together", async ({ page }) => {
  await openTranscript(page, "talk.wav", talk(20));
  await startEditing(page);
  await rename(page, 0, "Anna");
  await word(page, 0).click();
  await page.getByRole("textbox", { name: "Anna at 0:00" }).fill("Corrected.");
  await rename(page, 0, "Hannah"); // before the text had time to be saved
  await saved(page);

  await button(page, "Undo").click();
  await expect(paragraph(page, 2)).toContainText("Anna");
  await expect(page.getByRole("textbox", { name: "Anna at 0:00" })).toHaveValue("Corrected.");
  await button(page, "Undo").click();
  await expect(page.getByRole("textbox", { name: "Anna at 0:00" })).toHaveValue(/^This is a test/);
  await button(page, "Undo").click();
  await expect(paragraph(page, 2)).toContainText("Speaker 1");
  await expect(button(page, "Undo")).toHaveAttribute("aria-disabled", "true");
  await button(page, "Redo").click();
  await button(page, "Redo").click();
  await saved(page);
  await page.reload();
  await expect(paragraph(page, 2)).toContainText("Anna");
  await expect(paragraph(page, 0)).toContainText("Corrected.");

  await startEditing(page);
  await button(page, "Restore original").click();
  await button(page, "Restore").click();
  await expect(paragraph(page, 2)).toContainText("Speaker 1");
  await page.reload();
  await expect(paragraph(page, 2)).toContainText("Speaker 1");
  await expect(paragraph(page, 0)).toContainText("This is a test");
});

test("a single speaker is shown once they have a name", async ({ page }) => {
  await openTranscript(page, "short.wav", talk(3));
  await expect(paragraph(page, 0)).toContainText("0:00");
  await expect(paragraph(page, 0)).not.toContainText("Speaker");
  await startEditing(page);
  await rename(page, 0, "Anna");
  await saved(page);
  await button(page, "Done").click();
  await expect(paragraph(page, 0)).toContainText("Anna 0:00");
});

test("speakers can be named with the keyboard only", async ({ page }) => {
  await openTranscript(page, "talk.wav", talk(20));
  await button(page, "Edit").focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await expect(paragraph(page, 0).getByRole("button", { name: "Speaker 1" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(word(page, 0)).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Shift+Tab");
  await expect(paragraph(page, 1).getByRole("button", { name: "Speaker 2" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(nameField(page)).toBeFocused();
  await page.keyboard.type("David"); // replaces the old name, which is selected
  await page.keyboard.press("Enter");
  await expect(paragraph(page, 3)).toContainText("David");
  await expect(paragraph(page, 1).getByRole("button", { name: "David" })).toBeFocused();
});

test("two tabs keep the names of different speakers, and the first of the same", async ({
  page,
  context,
}) => {
  await openTranscript(page, "talk.wav", talk(20));
  const other = await context.newPage();
  await other.goto(page.url());
  await startEditing(page);
  await startEditing(other);
  await rename(page, 0, "Anna");
  await saved(page);

  await rename(other, 1, "David");
  await saved(other);
  await expect(paragraph(other, 0)).toContainText("Anna");

  await rename(page, 1, "Daniel");
  await expect(bar(page)).toContainText("so this was not saved: “Daniel”.");
  await expect(paragraph(page, 1)).toContainText("David");
  await rename(page, 1, "Daniel");
  await saved(page);
  await page.reload();
  await expect(paragraph(page, 0)).toContainText("Anna");
  await expect(paragraph(page, 1)).toContainText("Daniel");
});

test("a name survives a lost connection and a lost answer", async ({ page, context }) => {
  await openTranscript(page, "talk.wav", talk(20));
  await startEditing(page);
  await context.setOffline(true);
  await rename(page, 0, "Anna");
  await expect(bar(page)).toContainText("Not saved.");
  await expect(paragraph(page, 2)).toContainText("Anna");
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
  await expect(paragraph(page, 0)).toContainText("Anna");
  await expect(paragraph(page, 1)).toContainText("David");
});

test("only the name that clashes with another tab is given up", async ({ page, context }) => {
  await openTranscript(page, "talk.wav", talk(20));
  const other = await context.newPage();
  await other.goto(page.url());
  await startEditing(page);
  await startEditing(other);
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
  await expect(paragraph(page, 0)).toContainText("Hannah");
  await page.reload();
  await expect(paragraph(page, 0)).toContainText("Hannah");
  await expect(paragraph(page, 1)).toContainText("David");
});

test("a name given while another is being saved does not replace that of another tab", async ({
  page,
  context,
}) => {
  await openTranscript(page, "talk.wav", talk(20));
  const other = await context.newPage();
  await other.goto(page.url());
  await startEditing(page);
  await startEditing(other);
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
  await expect(paragraph(page, 0)).toContainText("Anna");
  await expect(paragraph(page, 1)).toContainText("Bob");
});

test("a name that arrives from another tab while the window is open is not replaced", async ({
  page,
  context,
}) => {
  await openTranscript(page, "talk.wav", talk(20));
  const other = await context.newPage();
  await other.goto(page.url());
  await startEditing(page);
  await startEditing(other);
  await rename(other, 1, "Bob");
  await saved(other);

  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/files/*", async (route) => {
    if (route.request().method() === "POST") await held;
    await route.fallback();
  });
  await rename(page, 0, "Anna");
  await paragraph(page, 1).getByRole("button", { name: "Speaker 2, change name" }).click();
  await nameField(page).fill("Carl");
  release();
  await expect(paragraph(page, 1)).toContainText("Bob"); // behind the window
  await button(page, "Save name").click();

  await expect(bar(page)).toContainText("so this was not saved: “Carl”.");
  await page.reload();
  await expect(paragraph(page, 0)).toContainText("Anna");
  await expect(paragraph(page, 1)).toContainText("Bob");
});
