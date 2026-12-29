import { expect, type Page, test } from "@playwright/test";

import { signUpAsNewUser } from "./accounts";
import {
  button,
  clickBefore,
  expectSaved,
  openTranscript,
  paragraph,
  play,
  talk,
  text,
  word,
} from "./transcripts";

// Two hours of speech.
const PARAGRAPHS = 900;
const WORDS = 21; // in each
const SENTENCE =
  "so we walked through the garden and talked about a plan for the next year with all of our old friends";

/** How long the page takes to show each typed letter, in milliseconds. */
async function typingTimes(page: Page) {
  await page.evaluate(() => {
    const times: number[] = [];
    Object.assign(window, { times });
    const measure = () => {
      const pressed = performance.now();
      requestAnimationFrame(() => setTimeout(() => times.push(performance.now() - pressed)));
    };
    document.addEventListener("keydown", measure, true);
  });
  // Long enough for saving to happen in between.
  await page.keyboard.type("this is a new sentence, typed right here ", { delay: 80 });
  await page.waitForTimeout(500);
  const times = await page.evaluate(() => (window as unknown as { times: number[] }).times);
  times.sort((one, other) => one - other);
  const at = (part: number) => Math.round(times[Math.floor((times.length - 1) * part)]);
  return { median: at(0.5), p95: at(0.95), longest: at(1) };
}

test("a text of two hours can be saved, loaded and edited quickly", async ({
  page,
  request,
  context,
}) => {
  test.setTimeout(300_000);
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await signUpAsNewUser(page, request);
  await openTranscript(page, "talk.wav", talk(20));
  await page.evaluate(
    ([sentence, count]) => navigator.clipboard.writeText(Array(count).fill(sentence).join("\n")),
    [SENTENCE, PARAGRAPHS] as const,
  );
  await clickBefore(page, 0);
  await page.keyboard.press("Control+a");
  await page.keyboard.press("Control+v");
  await expect(text(page).locator(".turn")).toHaveCount(PARAGRAPHS);
  await expect(page.getByRole("group", { name: "Editing" })).toContainText("Saving…");
  await expect(page.getByRole("status").getByText("Saved", { exact: true })).toBeVisible({
    timeout: 60_000,
  });

  const before = Date.now();
  await page.reload();
  await expect(paragraph(page, 0)).toBeVisible({ timeout: 30_000 });
  const loading = Date.now() - before;
  await expect(text(page).locator("[data-start]")).toHaveCount(PARAGRAPHS * WORDS);
  await word(page, 9_000).click();
  const typing = await typingTimes(page);
  await play(page);
  const typingWhilePlaying = await typingTimes(page);
  await expectSaved(page);

  await page.keyboard.press("Control+f");
  await page.getByRole("textbox", { name: "Find", exact: true }).fill("garden");
  await page.getByRole("textbox", { name: "Replace with" }).fill("park");
  await expect(page.getByRole("search").getByRole("status")).toHaveText(`1 of ${PARAGRAPHS}`);
  await button(page, "Replace all").click();
  await expect(page.getByRole("search").getByRole("status")).toHaveText("No results");
  await expect(page.getByRole("status").getByText("Saved", { exact: true })).toBeVisible({
    timeout: 60_000,
  });
  await page.reload();
  await expect(paragraph(page, PARAGRAPHS - 1)).toContainText("through the park and");

  console.log(JSON.stringify({ loading, typing, typingWhilePlaying }));
  expect(typing.p95).toBeLessThan(100);
  expect(typingWhilePlaying.p95).toBeLessThan(100);
});
