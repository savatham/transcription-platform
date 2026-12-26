import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { expect, type Page, test } from "@playwright/test";

import { signUpAsNewUser } from "./accounts";
import { choose, wav } from "./recordings";

// The test engine gives every word 0.4 seconds, one after the other from the start.
const SECONDS_PER_WORD = 0.4;
const ALLOWED_DELAY_MS = 150;

const talk = (seconds: number) => wav(seconds * 32_000 + 44);

const player = (page: Page) => page.getByLabel(/^Recording: /);
const now = (page: Page) => page.locator(".now");
const ball = (page: Page) => page.locator(".ball");
const word = (page: Page, index: number) => page.locator("[data-start]").nth(index);

async function openTranscript(page: Page, name: string, content: Buffer) {
  await choose(page, name, content);
  await page.getByRole("button", { name: `Transcribe: ${name}` }).click({ timeout: 20_000 });
  await expect(page.getByRole("row", { name: new RegExp(name) })).toContainText("Transcribed", {
    timeout: 20_000,
  });
  await page.getByRole("link", { name }).click();
  await player(page).evaluate((audio: HTMLAudioElement) => (audio.muted = true));
}

const play = (page: Page) => player(page).evaluate((audio: HTMLAudioElement) => audio.play());
const pause = (page: Page) => player(page).evaluate((audio: HTMLAudioElement) => audio.pause());
const position = (page: Page) =>
  player(page).evaluate((audio: HTMLAudioElement) => audio.currentTime);

/** Watches every frame for a while. Returns the longest time that a wrong word was marked. */
const longestDelay = (page: Page, milliseconds: number) =>
  player(page).evaluate(
    async (audio: HTMLAudioElement, [milliseconds, secondsPerWord]) => {
      const words = Array.from(document.querySelectorAll("[data-start]"));
      const ball = document.querySelector(".ball")!;
      const seen = new Set<number>();
      const end = performance.now() + milliseconds;
      let longest = 0;
      while (performance.now() < end) {
        await new Promise(requestAnimationFrame);
        const marked = words.findIndex((word) => word.classList.contains("now"));
        const [starts, ends] = [marked * secondsPerWord, (marked + 1) * secondsPerWord];
        const late = Math.max(starts - audio.currentTime, audio.currentTime - ends, 0);
        longest = Math.max(longest, (late / audio.playbackRate) * 1000);
        // Early in a word the ball rests on it. Later it is on its way to the next one.
        if (audio.currentTime > starts && audio.currentTime < starts + 0.1) {
          const [dot, box] = [ball.getBoundingClientRect(), words[marked].getBoundingClientRect()];
          const middle = dot.left + dot.width / 2;
          const isOnWord = middle >= box.left && middle <= box.right;
          if (!isOnWord || Math.abs(dot.bottom - box.top) > 4) return Infinity;
          seen.add(marked);
        }
      }
      return seen.size < 3 ? Infinity : longest;
    },
    [milliseconds, SECONDS_PER_WORD],
  );

test("the ball stays with the sound through speed changes, jumps and pauses", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await signUpAsNewUser(page, request);
  await openTranscript(page, "talk.wav", talk(30));

  await play(page);
  expect(await longestDelay(page, 3_000)).toBeLessThan(ALLOWED_DELAY_MS);
  for (const speed of ["2", "0.5"]) {
    await page.getByLabel("Speed").selectOption(speed);
    expect(await longestDelay(page, 3_000)).toBeLessThan(ALLOWED_DELAY_MS);
  }
  await page.getByLabel("Speed").selectOption("1");

  await word(page, 40).click();
  expect(await position(page)).toBeGreaterThanOrEqual(16);
  expect(await longestDelay(page, 2_000)).toBeLessThan(ALLOWED_DELAY_MS);
  // Renaming loads the page's data again. The sound and the ball must go on.
  await page.getByLabel("Name", { exact: true }).fill("Interview");
  await page.getByRole("button", { name: "Rename" }).click();
  await expect(page.getByRole("heading", { name: "Interview" })).toBeVisible();
  expect(await longestDelay(page, 2_000)).toBeLessThan(ALLOWED_DELAY_MS);

  await pause(page);
  await word(page, 5).click();
  await expect(word(page, 5)).toHaveClass("now");
  await expect(now(page)).toHaveCount(1);
  expect(await position(page)).toBeCloseTo(2, 2);
});

test("the text follows along until the user scrolls away", async ({ page, request }) => {
  test.setTimeout(120_000);
  await page.setViewportSize({ width: 320, height: 700 });
  await signUpAsNewUser(page, request);
  await openTranscript(page, "talk.wav", talk(30));
  const follow = page.getByRole("button", { name: "Follow along" });

  await page.getByLabel("Speed").selectOption("2");
  await play(page);
  await word(page, 40).evaluate((word: HTMLElement) => word.click());
  await expect(now(page)).toBeInViewport();
  await expect(player(page)).toBeInViewport({ ratio: 1 });
  await page.waitForTimeout(1_200); // its own scrolling must not count as the user's
  await expect(follow).toBeHidden();

  await page.mouse.move(160, 600);
  await page.mouse.wheel(0, -5_000);
  await expect(follow).toBeVisible();
  await page.waitForTimeout(1_000); // several words later it still leaves the page alone
  await expect(now(page)).not.toBeInViewport();

  await follow.click();
  await expect(now(page)).toBeInViewport();
  await page.waitForTimeout(1_200);
  await expect(follow).toBeHidden();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
});

test("the text can be used with the keyboard and without motion", async ({ page, request }) => {
  test.setTimeout(120_000);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await signUpAsNewUser(page, request);
  await openTranscript(page, "talk.wav", talk(20));

  await page.getByRole("button", { name: "Word", exact: true }).focus();
  await page.keyboard.press("Tab");
  await expect(word(page, 0)).toBeFocused();
  for (const key of ["ArrowDown", "ArrowRight", "ArrowRight", "ArrowLeft"]) {
    await page.keyboard.press(key);
  }
  await expect(word(page, 11)).toBeFocused(); // the second word of the second speaker
  await page.keyboard.press("Enter");
  await expect(word(page, 11)).toHaveClass("now");
  expect(await position(page)).toBeCloseTo(11 * SECONDS_PER_WORD, 2);
  // Tab leaves the text, and comes back to the same word.
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Name", { exact: true })).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(word(page, 11)).toBeFocused();

  await expect(ball(page)).toBeHidden();
  await play(page);
  // Looks at every frame: `expect` looks about once a second, and a word lasts only 0.4 s.
  await page.waitForFunction(
    () => document.querySelectorAll("[data-start]")[13].className === "now",
    null,
    { timeout: 5_000 },
  );
});

test("the ball follows the sound of a video that cannot be shown", async ({ page, request }) => {
  test.setTimeout(120_000);
  await signUpAsNewUser(page, request);
  const video = readFileSync(resolve(__dirname, "../fixtures/no-picture.mp4"));
  await openTranscript(page, "video.mp4", video);
  await expect(page.getByText("so you hear only the sound.")).toBeVisible();

  await page.getByLabel("Speed").selectOption("1.5");
  await play(page);

  expect(await longestDelay(page, 3_000)).toBeLessThan(ALLOWED_DELAY_MS);
  expect(await player(page).evaluate((audio: HTMLAudioElement) => audio.playbackRate)).toBe(1.5);
});
