/** Steps that several tests share: opening a transcript and playing it. */
import { expect, type Page } from "@playwright/test";

import { choose, wav } from "./recordings";

export const talk = (seconds: number) => wav(seconds * 32_000 + 44);

export const player = (page: Page) => page.getByLabel(/^Recording: /);
export const now = (page: Page) => page.locator(".now");
export const word = (page: Page, index: number) => page.locator("[data-start]").nth(index);

export const button = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true });
export const paragraph = (page: Page, index: number) =>
  page.getByRole("list").getByRole("listitem").nth(index);
/** Shows whether everything is saved. */
export const bar = (page: Page) => page.getByRole("group", { name: "Editing" });
export const startEditing = (page: Page) => button(page, "Edit").click();

export async function openTranscript(page: Page, name: string, content: Buffer) {
  await choose(page, name, content);
  await page.getByRole("button", { name: `Transcribe: ${name}` }).click({ timeout: 20_000 });
  await expect(page.getByRole("row", { name: new RegExp(name) })).toContainText("Transcribed", {
    timeout: 20_000,
  });
  await page.getByRole("link", { name }).click();
  await player(page).evaluate((audio: HTMLAudioElement) => (audio.muted = true));
}

export const play = (page: Page) => player(page).evaluate((audio: HTMLAudioElement) => audio.play());
export const pause = (page: Page) => player(page).evaluate((audio: HTMLAudioElement) => audio.pause());
export const position = (page: Page) =>
  player(page).evaluate((audio: HTMLAudioElement) => audio.currentTime);
