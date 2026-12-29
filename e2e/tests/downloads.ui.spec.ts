import { readFile } from "node:fs/promises";

import { expect, type Page, test } from "@playwright/test";

import { signUpAsNewUser } from "./accounts";
import { choose, wav } from "./recordings";
import { openDownloads } from "./transcripts";

async function download(page: Page, button: string) {
  const file = page.waitForEvent("download");
  await page.getByRole("button", { name: button, exact: true }).click();
  const saved = await file;
  return { name: saved.suggestedFilename(), content: await readFile(await saved.path()) };
}

test("a user downloads a transcript as text, PDF and Word", async ({ page, request }) => {
  test.setTimeout(120_000);
  await signUpAsNewUser(page, request);
  await choose(page, "Jörg.wav", wav(320_044));
  const link = page.getByRole("link", { name: "Jörg.wav" });
  const early = await page.request.get(`${await link.getAttribute("href")}/transcript-file?format=pdf`);
  expect(early.status()).toBe(404);
  expect((await early.json()).error.message).toBe("This file has no transcript yet.");

  await page.getByRole("button", { name: "Transcribe: Jörg.wav" }).click({ timeout: 20_000 });
  await expect(page.getByRole("row", { name: /Jörg/ })).toContainText("Transcribed", {
    timeout: 20_000,
  });
  await link.click();

  await openDownloads(page);
  const text = await download(page, "Text");
  expect(text.name).toBe("Jörg.txt");
  expect(text.content.toString()).toContain("This text is made up.");
  expect(text.content.toString()).toContain("Speaker 2  0:04\nIt lets us try every step");
  const pdf = await download(page, "PDF");
  expect(pdf.name).toBe("Jörg.pdf");
  expect(pdf.content.subarray(0, 5).toString()).toBe("%PDF-");
  const word = await download(page, "Word");
  expect(word.name).toBe("Jörg.docx");
  expect(word.content.subarray(0, 2).toString()).toBe("PK");

  await page.getByLabel("Speaker names").uncheck();
  await page.getByLabel("Times").uncheck();
  const plain = (await download(page, "Text")).content.toString();
  expect(plain).toContain("It lets us try every step");
  expect(plain).not.toContain("Speaker");
  expect(plain).not.toContain("0:04");

  await page.route(/transcript-file/, (route) => route.abort());
  await page.getByRole("button", { name: "PDF", exact: true }).click();
  await expect(page.getByText("We can't reach the service right now.")).toBeVisible();
});
