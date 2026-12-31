import { readFile } from "node:fs/promises";

import { expect, type Page, test } from "@playwright/test";

import { signUpAsNewUser } from "./accounts";
import {
  bar,
  button,
  clickBefore,
  expectSaved,
  openDownloads,
  openTranscript,
  paragraph,
  play,
  player,
  position,
  rewrite,
  speaker,
  speakerName,
  spokenWord,
  talk,
  text,
  word,
} from "./transcripts";

// The test engine always "hears" the same sentences, with 0.4 seconds for every word.
const FIRST = "This is a test transcript, not what was really said.";
const SECOND = "It lets us try every step without paying for a real one.";
const THIRD = "Each word has its own start and end time.";

const question = (page: Page) =>
  page.getByRole("alert").filter({ hasText: "changed in another tab" });
const lines = (page: Page) => text(page).locator(".turn p");
/** Every word of a paragraph with its start. */
const starts = (page: Page, index: number) =>
  paragraph(page, index)
    .locator("[data-start]")
    .evaluateAll((words) => words.map((word) => [word.textContent, Number(word.getAttribute("data-start"))]));

async function download(page: Page) {
  const file = page.waitForEvent("download");
  await openDownloads(page);
  await button(page, "Text").click();
  return readFile(await (await file).path(), "utf8");
}

test.beforeEach(async ({ page, request, context }) => {
  test.setTimeout(120_000);
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await signUpAsNewUser(page, request);
  await openTranscript(page, "talk.wav", talk(20));
});

test("a user edits anywhere in the text and it stays in time with the sound", async ({ page }) => {
  const count = await lines(page).count();
  const [first, second] = [await starts(page, 0), await starts(page, 1)];

  // From the middle of one paragraph into the next.
  await clickBefore(page, 3);
  expect(await position(page)).toBeCloseTo(1.2, 2); // to listen to that place
  await word(page, 12).click({ modifiers: ["Shift"], position: { x: 1, y: 8 } });
  await page.keyboard.type("new text, ");
  await expect(lines(page).first()).toHaveText(
    "This is a new text, us try every step without paying for a real one.",
  );
  await expect(lines(page)).toHaveCount(count - 1);
  await expectSaved(page);
  await button(page, "Undo").click();
  await expect(lines(page)).toHaveCount(count);
  expect([await starts(page, 0), await starts(page, 1)]).toEqual([first, second]);

  // Split a paragraph in the middle, and join it again.
  await clickBefore(page, 5);
  await page.keyboard.press("Enter");
  await expect(lines(page).nth(1)).toHaveText("not what was really said.");
  await expect(paragraph(page, 1)).toContainText("0:02");
  expect([...(await starts(page, 0)), ...(await starts(page, 1))]).toEqual(first);
  await expectSaved(page);
  await page.keyboard.press("Backspace");
  await expect(lines(page).first()).toHaveText(FIRST);
  await clickBefore(page, 5);
  await page.keyboard.press("Enter");

  // New words get a time once they are saved, and the ball does not skip them.
  await clickBefore(page, 5);
  await page.keyboard.type("really ");
  await expect(word(page, 5)).toHaveText("really");
  await expectSaved(page);
  await clickBefore(page, 5);
  await expect.poll(() => spokenWord(page)).toBe("really");

  const file = await download(page);
  expect(file).toContain("Speaker 1  0:00\nThis is a test transcript,\n");
  expect(file).toContain("Speaker 1  0:01\nreally not what was really said.");

  await page.reload();
  await expect(lines(page).nth(1)).toHaveText("really not what was really said.");
  await expect(word(page, 5)).toHaveText("really");
  await button(page, "Restore original").click();
  await button(page, "Keep my corrections").click();
  await expect(lines(page).nth(1)).toHaveText("really not what was really said.");
  await button(page, "Restore original").click();
  await button(page, "Restore").click();
  await expect(lines(page).first()).toHaveText(FIRST);
  await expect(button(page, "Restore original")).toHaveAttribute("aria-disabled", "true");
  await expect(button(page, "Undo")).toHaveAttribute("aria-disabled", "true");
  await rewrite(page, 0, "After restoring.");
  await expectSaved(page);
  await page.reload();
  await expect(lines(page).first()).toHaveText("After restoring.");
  await expect(lines(page).nth(1)).toHaveText(SECOND);
});

test("a paragraph can be given to somebody else, also to someone new", async ({ page }) => {
  await clickBefore(page, 5);
  await page.keyboard.press("Enter");
  await speaker(page, 1).selectOption("Speaker 2");
  await page.keyboard.type("so: "); // the cursor is still where it was
  await expect(lines(page).nth(1)).toHaveText("so: not what was really said.");
  await speaker(page, 2).selectOption("New speaker");
  await expect(speakerName(page, 2)).toHaveText("Speaker 3");
  await expect(speakerName(page, 0)).toHaveText("Speaker 1");
  await expectSaved(page);

  await page.reload();
  await expect(speakerName(page, 1)).toHaveText("Speaker 2");
  await expect(speakerName(page, 2)).toHaveText("Speaker 3");
  expect(await download(page)).toContain("Speaker 3  0:04\nIt lets us");
});

test("a word is replaced everywhere and keeps its place in the recording", async ({ page }) => {
  await clickBefore(page, 0);
  await page.keyboard.press("Control+f");
  await page.getByRole("textbox", { name: "Find", exact: true }).fill("word");
  await page.getByRole("textbox", { name: "Replace with" }).fill("syllable");
  const results = page.getByRole("search").getByRole("status");
  await expect(results).toHaveText("1 of 2"); // also "words"
  await page.getByLabel("Whole words").check();
  await expect(results).toHaveText("1 of 1");
  const before = await word(page, 23).getAttribute("data-start");
  await expect(word(page, 23)).toHaveText("word");
  await button(page, "Replace all").click();
  await expect(results).toHaveText("No results");
  await expect(word(page, 23)).toHaveText("syllable");
  await expect(word(page, 23)).toHaveAttribute("data-start", before!);
  await expectSaved(page);
  await page.keyboard.press("Escape"); // closes the search first
  await expect(page.getByRole("search")).toBeHidden();
  await button(page, "Undo").click();
  await expect(lines(page).nth(2)).toHaveText(THIRD);
});

test("changes in several paragraphs can be undone and redone", async ({ page }) => {
  await rewrite(page, 0, "First change.");
  await paragraph(page, 1).locator("p").click({ clickCount: 3 });
  await page.keyboard.press("Delete");
  await expect(lines(page).nth(1)).toHaveText("");
  await expectSaved(page);

  await page.keyboard.press("Control+z");
  await expect(lines(page).nth(1)).toHaveText(SECOND);
  await page.keyboard.press("Control+z");
  await expect(lines(page).first()).toHaveText(FIRST);
  await expect(button(page, "Undo")).toHaveAttribute("aria-disabled", "true");
  await expect(word(page, 9)).toHaveAttribute("data-start", "3.6"); // its times are back too
  await expectSaved(page);

  await page.keyboard.press("Control+Shift+z");
  await expect(lines(page).first()).toHaveText("First change.");
  await expect(word(page, 1)).toHaveText("change."); // with the time it had got
  await page.keyboard.press("Control+y");
  await expect(lines(page).nth(1)).toHaveText("");
  await expectSaved(page);
  await page.reload();
  await expect(lines(page).nth(1)).toHaveText("");
  await expect(lines(page).nth(2)).toHaveText(THIRD);
  expect(await download(page)).not.toContain("Speaker 2  0:04");
});

test("pasting brings in only plain text, and moved words keep their times", async ({ page }) => {
  await page.evaluate(async () => {
    const html =
      '<h1>Big <b>bold</b></h1><ul><li>a <a href="https://example.com">link</a></li></ul>' +
      '<p>and <span data-start="1" data-end="2">fake</span><img src="x"></p>';
    const type = "text/html";
    await navigator.clipboard.write([new ClipboardItem({ [type]: new Blob([html], { type }) })]);
  });
  await clickBefore(page, 0);
  await page.keyboard.press("Control+v");
  await expect(lines(page).nth(0)).toHaveText("Big bold");
  await expect(lines(page).nth(1)).toHaveText("a link");
  await expect(lines(page).nth(2)).toHaveText(`and fake${FIRST}`);
  await expect(text(page).locator("h1, b, ul, a, img")).toHaveCount(0);
  await expect(speakerName(page, 1)).toHaveText("Speaker 1");
  await expectSaved(page);
  await page.keyboard.press("Control+z");
  await expect(lines(page).first()).toHaveText(FIRST);
  await expectSaved(page);

  // Cut "test transcript, " and put it in front of the first word.
  await clickBefore(page, 3);
  await word(page, 5).click({ modifiers: ["Shift"], position: { x: 1, y: 8 } });
  await page.keyboard.press("Control+x");
  await clickBefore(page, 0);
  await page.keyboard.press("Control+v");
  await expect(lines(page).first()).toContainText("test transcript, This is a not what");
  expect((await starts(page, 0)).slice(0, 3)).toEqual([
    ["test", 1.2],
    ["transcript,", 1.6],
    ["This", 0],
  ]);
  // The second copy is new to the recording.
  await page.keyboard.press("Control+v");
  await expectSaved(page);
  const times = (await starts(page, 0)).map(([, start]) => start);
  expect(new Set(times).size).toBe(times.length);
});

test("everything can be done with the keyboard", async ({ page }) => {
  await button(page, "Undo").focus();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(button(page, "Change speaker")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(speaker(page, 0)).toBeFocused();
  await page.keyboard.press("Escape"); // into the text
  await expect(text(page)).toBeFocused();
  await page.keyboard.press("Control+Home");
  await page.keyboard.type("Well, ");
  await expect(lines(page).first()).toHaveText(`Well, ${FIRST}`);

  await page.keyboard.press("Escape");
  const isPaused = () => player(page).evaluate((audio: HTMLAudioElement) => audio.paused);
  await expect.poll(isPaused).toBe(false);
  await page.keyboard.press("Escape");
  await expect.poll(isPaused).toBe(true);
  const before = await position(page);
  await page.keyboard.press("Control+.");
  expect(await position(page)).toBeCloseTo(before + 3, 1);
  await page.keyboard.press("Control+,");
  expect(await position(page)).toBeCloseTo(before, 1);
  await page.keyboard.press("Tab"); // leaves the text
  await expect(text(page)).not.toBeFocused();
});

test("corrections survive a lost connection and leaving the page", async ({ page, context }) => {
  await context.setOffline(true);
  await rewrite(page, 0, "Typed without a connection.");
  await expect(bar(page)).toContainText("Not saved.");
  await rewrite(page, 1, "And another one.");
  await openDownloads(page);
  await button(page, "Text").click();
  await expect(page.getByText("Your latest corrections are not saved yet")).toBeVisible();
  await expect(lines(page).first()).toHaveText("Typed without a connection.");

  await context.setOffline(false);
  await expectSaved(page);

  // Away and back before the last words had time to be saved.
  await rewrite(page, 1, "The very last words.");
  await page.getByRole("link", { name: "All files" }).click();
  await page.getByRole("link", { name: "talk.wav" }).click();
  await expect(lines(page).nth(1)).toHaveText("The very last words.");
  await expectSaved(page);
  await page.reload();
  await expect(lines(page).first()).toHaveText("Typed without a connection.");
  await expect(lines(page).nth(1)).toHaveText("The very last words.");
});

test("an older tab asks before it replaces newer text", async ({ page, context }) => {
  const older = await context.newPage();
  await older.goto(page.url());
  await rewrite(page, 0, "From the first tab.");
  await expectSaved(page);

  await rewrite(older, 0, "From the older tab.");
  await expect(question(older)).toContainText("From the first tab.");
  await expect(bar(older)).toContainText("Not saved");
  await button(older, "Keep the other text").click();
  await expect(lines(older).first()).toHaveText("From the first tab.");
  await expectSaved(older);

  await rewrite(older, 0, "Both agree now.");
  await expectSaved(older);
  await rewrite(page, 0, "My own words.");
  await expect(question(page)).toContainText("Both agree now.");
  await button(page, "Keep my text").click();
  await expectSaved(page);
  await page.reload();
  await expect(lines(page).first()).toHaveText("My own words.");
});

test("two tabs change different paragraphs without a question", async ({ page, context }) => {
  const other = await context.newPage();
  await other.goto(page.url());
  await clickBefore(page, 5);
  await page.keyboard.press("Enter"); // a new paragraph
  await rewrite(page, 3, "From the first tab.");
  await expectSaved(page);

  await rewrite(other, 1, "From the other tab.");
  await expectSaved(other);
  // It also brings the changes of the first tab here.
  await expect(lines(other).nth(1)).toHaveText("not what was really said.");
  await expect(lines(other).nth(3)).toHaveText("From the first tab.");
  await expect(question(other)).toBeHidden();

  const expected = [
    "This is a test transcript,",
    "not what was really said.",
    "From the other tab.",
    "From the first tab.",
  ];
  expect((await lines(other).allTextContents()).slice(0, 4).map((line) => line.trim())).toEqual(expected);
  await page.reload();
  await expect(lines(page).nth(2)).toHaveText(expected[2]);
  expect((await lines(page).allTextContents()).slice(0, 4)).toEqual(expected);
});

test("a paragraph that another tab has removed is not lost if it was changed", async ({
  page,
  context,
}) => {
  const other = await context.newPage();
  await other.goto(page.url());
  await clickBefore(page, 10); // the first word of the second paragraph
  await page.keyboard.press("Backspace"); // joins it with the first
  await expectSaved(page);

  await rewrite(other, 1, "Changed here.");
  await expect(question(other)).toContainText(`${FIRST} Changed here.`);
  await button(other, "Keep my text").click();
  await expectSaved(other);
  await page.reload();
  await expect(lines(page).nth(0)).toHaveText(FIRST);
  await expect(lines(page).nth(1)).toHaveText("Changed here.");
  await expect(lines(page).nth(2)).toHaveText(THIRD);
});

test("undo does not remove what another tab has written", async ({ page, context }) => {
  await rewrite(page, 0, "From this tab.");
  await expectSaved(page);
  const other = await context.newPage();
  await other.goto(page.url());
  await rewrite(other, 0, "From the other tab.");
  await expectSaved(other);

  // Renaming loads the page's data again, with the text of the other tab.
  await page.getByLabel("Name", { exact: true }).fill("Interview");
  await button(page, "Rename").click();
  await expect(lines(page).first()).toHaveText("From the other tab.");
  await button(page, "Undo").click();
  await expect(button(page, "Undo")).toHaveAttribute("aria-disabled", "true");
  await expect(lines(page).first()).toHaveText("From the other tab.");
  await page.reload();
  await expect(lines(page).first()).toHaveText("From the other tab.");
});

test("what is typed right after Enter stays in the new paragraph on a slow computer", async ({ page }) => {
  /** The keys wait until the page is free again, and then all arrive before it is drawn. */
  const typeWhileBusy = async (...keys: string[]) => {
    const busy = page.evaluate(() => {
      const end = performance.now() + 500;
      while (performance.now() < end);
    });
    await page.waitForTimeout(100);
    await Promise.all([busy, ...keys.map((key) => page.keyboard.press(key))]);
  };
  const expectFirstLines = async (...expected: string[]) => {
    for (const [index, line] of expected.entries()) {
      await expect(lines(page).nth(index)).toHaveText(line);
    }
  };
  await rewrite(page, 0, "One");
  await typeWhileBusy("Enter", "T", "w", "o");
  await expectFirstLines("One", "Two", SECOND, THIRD);

  const lets = paragraph(page, 2).getByText("lets", { exact: true }); // in the middle
  await lets.click({ position: { x: 1, y: 8 } });
  await typeWhileBusy("Enter", "A", "h", "Space");
  await expectFirstLines("One", "Two", "It ", `Ah ${SECOND.slice(3)}`, THIRD);
  await expectSaved(page);
});

test("a lost answer is not mistaken for another tab", async ({ page }) => {
  let isLost = false;
  await page.route("**/files/*", async (route) => {
    if (isLost || !route.request().postData()?.includes("Half")) return route.fallback();
    isLost = true;
    await route.fetch(); // it arrives and is stored
    await route.abort();
  });
  await rewrite(page, 0, "Half a sentence");
  await page.keyboard.press("Enter");
  await page.keyboard.type("with a new paragraph");
  await expect(bar(page)).toContainText("Not saved.");
  await page.keyboard.type(", and the rest.");

  await expectSaved(page);
  await expect(question(page)).toBeHidden();
  await page.reload();
  await expect(lines(page).nth(0)).toHaveText("Half a sentence");
  await expect(lines(page).nth(1)).toHaveText("with a new paragraph, and the rest.");
  await expect(lines(page).nth(2)).toHaveText(SECOND);
});

/** The next save arrives and is stored, but its answer gets lost. */
async function loseNextAnswer(page: Page) {
  let isLost = false;
  await page.route("**/files/*", async (route) => {
    if (isLost || !route.request().postData()?.includes('"changed"')) return route.fallback();
    isLost = true;
    await route.fetch();
    await route.abort();
  });
}

test("undoing a split whose answer was lost keeps the text once", async ({ page }) => {
  await loseNextAnswer(page);
  await clickBefore(page, 5);
  await page.keyboard.press("Enter");
  await expect(bar(page)).toContainText("Not saved.");
  await page.keyboard.press("Control+z");
  await expect(lines(page).first()).toHaveText(FIRST);
  await expect(bar(page).getByRole("status")).not.toHaveText("Saved");
  // Loads the page's data again, with the split that is stored.
  await page.getByLabel("Name", { exact: true }).fill("Interview");
  await button(page, "Rename").click();
  await expect(page.getByRole("heading", { name: "Interview" })).toBeVisible();
  await expectSaved(page);
  await expect(question(page)).toBeHidden();
  for (const reload of [false, true]) {
    if (reload) await page.reload();
    await expect(lines(page).nth(0)).toHaveText(FIRST);
    await expect(lines(page).nth(1)).toHaveText(SECOND);
  }
});

test("splitting again after a lost answer does not store the text twice", async ({ page }) => {
  await loseNextAnswer(page);
  await clickBefore(page, 5);
  await page.keyboard.press("Enter");
  await expect(bar(page)).toContainText("Not saved.");
  await page.keyboard.press("Control+z");
  await clickBefore(page, 5);
  await page.keyboard.press("Enter");
  await expectSaved(page);
  await page.reload();
  await expect(lines(page).nth(0)).toHaveText("This is a test transcript,");
  await expect(lines(page).nth(1)).toHaveText("not what was really said.");
  await expect(lines(page).nth(2)).toHaveText(SECOND);
});

test("two tabs that split at the same place keep the text once", async ({ page, context }) => {
  const other = await context.newPage();
  await other.goto(page.url());
  for (const tab of [page, other]) {
    await tab.bringToFront();
    await clickBefore(tab, 5);
    await tab.keyboard.press("Enter");
    await expectSaved(tab);
  }
  await other.reload();
  await expect(lines(other).nth(1)).toHaveText("not what was really said.");
  await expect(lines(other).nth(2)).toHaveText(SECOND);
});

test("a question about a joined paragraph covers both parts", async ({ page, context }) => {
  const other = await context.newPage();
  await other.goto(page.url());
  await clickBefore(page, 10);
  await page.keyboard.press("Backspace"); // joins the second paragraph with the first
  await expectSaved(page);

  await rewrite(other, 0, "Changed here.");
  await expect(question(other)).toContainText(`Changed here. ${SECOND}`);
  await expect(question(other)).toContainText(`${FIRST}${SECOND}`);
  await button(other, "Keep my text").click();
  await expectSaved(other);
  await other.reload();
  await expect(lines(other).nth(0)).toHaveText("Changed here.");
  await expect(lines(other).nth(1)).toHaveText(SECOND);
  await expect(lines(other).nth(2)).toHaveText(THIRD);
});

test("joining into a paragraph that is too long deletes nothing", async ({ page, context }) => {
  await page.evaluate(() => navigator.clipboard.writeText("longer ".repeat(2_846)));
  await clickBefore(page, 0);
  await page.keyboard.press("Control+v");
  await expectSaved(page);
  await clickBefore(page, 2_846 + 10);
  await page.keyboard.press("Backspace"); // now both are longer than the API accepts
  await expect(bar(page)).toContainText("this paragraph is too long");
  await page.waitForTimeout(2_500); // time enough to save
  const other = await context.newPage();
  await other.goto(page.url());
  await expect(lines(other).nth(1)).toHaveText(SECOND);
  await other.close();
  await page.bringToFront();
  await page.keyboard.press("Enter");
  await expectSaved(page);
  await page.reload();
  await expect(lines(page).nth(1)).toHaveText(SECOND);
});

test("the browser asks before unsaved text is lost", async ({ page, context }) => {
  const askedToLeave = async () => {
    const dialog = page.waitForEvent("dialog");
    await page.close({ runBeforeUnload: true });
    expect((await dialog).type()).toBe("beforeunload");
    await (await dialog).dismiss();
  };
  await rewrite(page, 0, "Just typed");
  await askedToLeave();

  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/files/*", async (route) => {
    if (route.request().method() === "POST") await held;
    await route.fallback();
  });
  const sent = page.waitForRequest((request) => !!request.postData()?.includes("way"));
  await rewrite(page, 0, "On its way");
  await sent;
  await askedToLeave();
  release();
  await expectSaved(page);

  // Signing out would lose it as well. "Cancel" keeps the user here.
  await context.setOffline(true);
  await rewrite(page, 0, "Not sent yet");
  page.once("dialog", (dialog) => void dialog.dismiss());
  await button(page, "Sign out").click();
  await expect(bar(page)).toContainText("Not saved.");
  await context.setOffline(false);
  await expectSaved(page);
  await rewrite(page, 0, "The last words before leaving.");
  const saved = page.waitForRequest((request) => !!request.postData()?.includes("leaving"));
  await button(page, "Sign out").click();
  await saved;
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("a problem with one paragraph or with restoring loses nothing", async ({ page, context }) => {
  await page.evaluate(() => navigator.clipboard.writeText("a ".repeat(10_001)));
  await clickBefore(page, 0);
  await page.keyboard.press("Control+v"); // longer than the API accepts
  await expect(bar(page)).toContainText("Not saved. Speaker 1 at 0:00: this paragraph is too long.");
  await clickBefore(page, 11); // in the second paragraph: pasted words have no time yet
  await page.keyboard.type("nonetheless ");
  await expect.poll(async () => (await starts(page, 1)).length).toBe(13); // it was saved
  await button(page, "Undo").click();
  await button(page, "Undo").click();
  await expect(lines(page).first()).toHaveText(FIRST);
  await expectSaved(page);

  await context.setOffline(true);
  await rewrite(page, 0, "Keep me.");
  await button(page, "Restore original").click();
  await button(page, "Restore").click();
  await expect(page.getByRole("dialog")).toContainText("We can't reach the service");
  await button(page, "Keep my corrections").click();
  await expect(lines(page).first()).toHaveText("Keep me.");
  await context.setOffline(false);
  await expectSaved(page);
  await page.reload();
  await expect(lines(page).first()).toHaveText("Keep me.");
});

test("typing while it plays leaves the page where it is", async ({ page }) => {
  await play(page);
  await clickBefore(page, 5);
  await page.keyboard.type("quickly ");
  await expect(lines(page).first()).toContainText("transcript, quickly not what");
  await expect(button(page, "Follow along")).toBeVisible();
  await expectSaved(page);
  await button(page, "Follow along").click();
  await expect(button(page, "Follow along")).toBeHidden();
});

/** Both tabs change the first paragraph, and this one gets the question. */
async function openQuestion(page: Page) {
  const other = await page.context().newPage();
  await other.goto(page.url());
  await rewrite(other, 0, "From the other tab.");
  await expectSaved(other);
  await page.bringToFront();
  await rewrite(page, 0, "From this tab.");
  await expect(question(page)).toContainText("From the other tab.");
}

test("joining a paragraph while a question is open does not delete it", async ({ page }) => {
  await openQuestion(page);
  await paragraph(page, 1)
    .locator("[data-start]")
    .first()
    .click({ position: { x: 1, y: 8 } });
  await page.keyboard.press("Backspace");
  await expect(lines(page).first()).toHaveText(`From this tab.${SECOND}`);
  await expect(question(page)).toContainText(`From the other tab. ${SECOND}`);

  await button(page, "Keep the other text").click();
  await expectSaved(page);
  for (const reload of [false, true]) {
    if (reload) await page.reload();
    await expect(lines(page).nth(0)).toHaveText("From the other tab.");
    await expect(lines(page).nth(1)).toHaveText(SECOND);
    await expect(lines(page).nth(2)).toHaveText(THIRD);
  }
});

test("splitting a paragraph while a question is open does not leave half of it", async ({
  page,
}) => {
  await openQuestion(page);
  await page.keyboard.press("Home");
  for (let word = 0; word < 2; word += 1) await page.keyboard.press("Control+ArrowRight");
  await page.keyboard.press("Enter");
  await page.keyboard.type("second "); // the cursor stays where it is
  await expect(lines(page).nth(1)).toHaveText("second tab.");

  await button(page, "Keep the other text").click();
  await expectSaved(page);
  for (const reload of [false, true]) {
    if (reload) await page.reload();
    await expect(lines(page).nth(0)).toHaveText("From the other tab.");
    await expect(lines(page).nth(1)).toHaveText(SECOND);
  }
});

test("find and replace starts afresh every time it is opened", async ({ page }) => {
  const search = page.getByRole("search");
  await clickBefore(page, 0);
  await page.keyboard.press("Control+f");
  await page.getByRole("textbox", { name: "Find", exact: true }).fill("word");
  await page.getByRole("textbox", { name: "Replace with" }).fill("syllable");
  await page.getByLabel("Whole words").check();
  await page.getByLabel("Match capitals").check();
  await page.keyboard.press("Escape");
  await expect(search).toBeHidden();

  await page.keyboard.press("Control+f");
  await page.getByRole("textbox", { name: "Find", exact: true }).fill("EACH WOR");
  await expect(search.getByRole("status")).toHaveText("1 of 1");
  await button(page, "Replace all").click();
  await expect(lines(page).nth(2)).toHaveText(/^d has its own/);
});

test("the original appears even if the answer to restoring it was lost", async ({ page }) => {
  await rewrite(page, 0, "Corrected.");
  await expectSaved(page);
  let isLost = false;
  await page.route("**/files/*", async (route) => {
    const { [`next-action`]: action } = route.request().headers();
    if (isLost || !action) return route.fallback();
    isLost = true;
    await route.fetch(); // it is restored
    await route.abort();
  });
  await button(page, "Restore original").click();
  await button(page, "Restore").click();
  await expect(page.getByRole("dialog")).toContainText("We can't reach the service");
  await button(page, "Keep my corrections").click();
  await expect(lines(page).first()).toHaveText(FIRST);
  await expectSaved(page);
});

test("a click on a tool leaves the cursor in the text", async ({ page }) => {
  await clickBefore(page, 5);
  await button(page, "Forward 3 s").click();
  await page.keyboard.type("still ");
  await expect(lines(page).first()).toContainText("transcript, still not what");
  await expectSaved(page);

  await button(page, "Restore original").click();
  await button(page, "Restore").click();
  await expect(lines(page).first()).toHaveText(FIRST);
  await expect(text(page)).toBeFocused();
});

test("an answer about one paragraph does not touch corrections in the next", async ({ page }) => {
  await openQuestion(page);
  await rewrite(page, 1, "Corrected meanwhile.");
  await rewrite(page, 2, "This one too.");
  await expect(question(page)).not.toContainText("Corrected meanwhile.");

  await button(page, "Keep the other text").click();
  await expect(question(page)).toBeHidden();
  await expectSaved(page);
  for (const reload of [false, true]) {
    if (reload) await page.reload();
    await expect(lines(page).nth(0)).toHaveText("From the other tab.");
    await expect(lines(page).nth(1)).toHaveText("Corrected meanwhile.");
    await expect(lines(page).nth(2)).toHaveText("This one too.");
  }
});

test("a question about a removed paragraph moves along when it is joined", async ({ page }) => {
  const other = await page.context().newPage();
  await other.goto(page.url());
  await paragraph(other, 1).locator("p").click({ clickCount: 3 });
  await other.keyboard.press("Backspace"); // its words
  await other.keyboard.press("Backspace"); // and the empty line
  await expect(lines(other).nth(1)).toHaveText(THIRD);
  await expectSaved(other);
  await other.close();
  await page.bringToFront();
  await rewrite(page, 1, "Changed");
  await expect(question(page)).toBeVisible();
  await page.keyboard.type(" here."); // the cursor stays where it is
  await expect(lines(page).nth(1)).toHaveText("Changed here.");

  await page.keyboard.press("Home");
  await page.keyboard.press("Backspace");
  await expect(lines(page).first()).toHaveText(`${FIRST}Changed here.`);
  await expect(question(page)).toBeVisible();
  await button(page, "Undo").click();
  await expect(lines(page).nth(1)).toHaveText("Changed here.");
  await expect(question(page)).toBeVisible();
  await button(page, "Redo").click();
  await expect(question(page)).toContainText(`${FIRST}Changed here.`);
  await button(page, "Keep my text").click();
  await expectSaved(page);
  await page.reload();
  await expect(lines(page).nth(0)).toHaveText(`${FIRST}Changed here.`);
  await expect(lines(page).nth(1)).toHaveText(THIRD);
});

test("restoring a file that was deleted meanwhile says so and lets the user go", async ({
  page,
}) => {
  await rewrite(page, 0, "Corrected.");
  await expectSaved(page);
  const other = await page.context().newPage();
  await other.goto(page.url());
  await button(other, "Delete talk.wav").click();
  await button(other, "Delete for good").click();
  await expect(other.getByText("You have no files yet.")).toBeVisible();
  await other.close();

  await button(page, "Restore original").click();
  await button(page, "Restore").click();
  await expect(bar(page)).toContainText("This file was deleted, or is no longer shared with you.");
  let hasAsked = false;
  page.on("dialog", (dialog) => {
    hasAsked = true;
    void dialog.accept();
  });
  await button(page, "Keep my corrections").click();
  await button(page, "Sign out").click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  expect(hasAsked).toBe(false);
});
