/** Steps that several tests share: opening a transcript and playing it. */
import { expect, type Page } from "@playwright/test";

import { choose, wav } from "./recordings";

export const talk = (seconds: number) => wav(seconds * 32_000 + 44);

export const player = (page: Page) => page.getByLabel(/^Recording: /);
export const text = (page: Page) => page.getByRole("textbox", { name: "Transcript" });
export const paragraph = (page: Page, index: number) => text(page).locator(".turn").nth(index);
export const word = (page: Page, index: number) => text(page).locator("[data-start]").nth(index);
export const speaker = (page: Page, index: number) => paragraph(page, index).getByRole("combobox");
/** What is written above a paragraph. */
export const speakerName = (page: Page, index: number) => speaker(page, index).locator("option:checked");

/** The word that is marked because it is being said. */
export const spokenWord = (page: Page) =>
  page.evaluate(() => [...(CSS.highlights.get("spoken") ?? [])].join());

export const button = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true });
/** Shows whether everything is saved. */
export const bar = (page: Page) => page.getByRole("group", { name: "Editing" });

export async function expectSaved(page: Page) {
  await expect(bar(page).getByRole("status")).toHaveText("Saved");
}

/** The choices are behind one button. */
export async function openDownloads(page: Page) {
  if (!(await button(page, "Text").isVisible())) await button(page, "Download").click();
}

/** Places the cursor in front of a word. */
export const clickBefore = (page: Page, index: number) =>
  word(page, index).click({ position: { x: 1, y: 8 } });

/** Selects a whole paragraph and types something else. */
export async function rewrite(page: Page, index: number, words: string) {
  await paragraph(page, index).locator("p").click({ clickCount: 3 });
  await page.keyboard.type(words);
}

export async function openTranscript(page: Page, name: string, content: Buffer) {
  await choose(page, name, content);
  await page.getByRole("button", { name: `Transcribe: ${name}` }).click({ timeout: 20_000 });
  await expect(page.getByRole("row", { name: new RegExp(name) })).toContainText("Transcribed", {
    timeout: 20_000,
  });
  await page.getByRole("link", { name }).click();
  await expect(text(page)).toBeVisible();
  await player(page).evaluate((audio: HTMLAudioElement) => (audio.muted = true));
}

export const play = (page: Page) => player(page).evaluate((audio: HTMLAudioElement) => audio.play());
export const pause = (page: Page) => player(page).evaluate((audio: HTMLAudioElement) => audio.pause());
export const position = (page: Page) =>
  player(page).evaluate((audio: HTMLAudioElement) => audio.currentTime);
