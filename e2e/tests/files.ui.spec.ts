import { expect, type Page, test } from "@playwright/test";

import { signUpAsNewUser } from "./accounts";

// docker-compose.e2e.yml lowers the limits to 1 MB and 60 seconds.

/** A quiet hum of this size. By default one second is 32,000 bytes. */
const wav = (size: number, samplesPerSecond = 16_000) => {
  const content = Buffer.alloc(size);
  content.write("RIFF", 0);
  content.writeUInt32LE(size - 8, 4);
  content.write("WAVEfmt ", 8);
  content.writeUInt32LE(16, 16);
  content.writeUInt16LE(1, 20); // uncompressed
  content.writeUInt16LE(1, 22); // one channel
  content.writeUInt32LE(samplesPerSecond, 24);
  content.writeUInt32LE(samplesPerSecond * 2, 28);
  content.writeUInt16LE(2, 32);
  content.writeUInt16LE(16, 34);
  content.write("data", 36);
  content.writeUInt32LE(size - 44, 40);
  for (let i = 44; i + 1 < size; i += 2) content.writeInt16LE((i % 100) * 20, i);
  return content;
};

const choose = (page: Page, name: string, buffer: Buffer) =>
  page
    .getByLabel("Upload an audio or video file")
    .setInputFiles({ name, mimeType: "", buffer });

test("a user uploads a file and finds it in their list", async ({ page, request, browser }) => {
  await signUpAsNewUser(page, request);
  await expect(page.getByText("You have no files yet.")).toBeVisible();

  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route(/:8333\//, async (route) => {
    await held;
    await route.continue();
  });
  await page.getByLabel("Upload an audio or video file").focus();
  await choose(page, "Team meeting.wav", wav(1024 * 1024));
  await expect(page.getByRole("progressbar", { name: /Team meeting\.wav/ })).toBeVisible();
  release();

  await expect(page.getByText("Team meeting.wav was uploaded.", { exact: false })).toBeVisible();
  await expect(page.getByLabel("Upload an audio or video file")).toBeFocused();
  const row = page.getByRole("row", { name: /Team meeting\.wav/ });
  await expect(row).toContainText("1 MB");
  await expect(row).toContainText(String(new Date().getFullYear()));
  // Appears without reloading, once the worker has measured it.
  await expect(row).toContainText("0:33", { timeout: 20_000 });
  await page.reload();
  await expect(row).toBeVisible();

  const other = await (await browser.newContext()).newPage();
  await signUpAsNewUser(other, request);
  await expect(other.getByText("You have no files yet.")).toBeVisible();
});

test("files that cannot be used are refused with the reason", async ({ page, request }) => {
  await signUpAsNewUser(page, request);
  const sent: string[] = [];
  page.on("request", (request) => {
    if (request.method() !== "GET") sent.push(request.url());
  });

  await choose(page, "long.wav", wav(1024 * 1024 + 1));
  await expect(page.getByText("The limit is 1 MB.")).toBeVisible();
  await choose(page, "notes.txt", Buffer.from("notes"));
  await expect(page.getByText("This type of file is not supported.")).toBeVisible();
  // Refused by the page itself, without asking the server.
  expect(sent).toEqual([]);

  await choose(page, "renamed.mp3", Buffer.from("only text, not sound"));
  await expect(page.getByText("does not look like a real audio or video file")).toBeVisible();
  await expect(page.getByText("You have no files yet.")).toBeVisible();
});

test("a lost connection is explained and the file can be sent again", async ({ page, request }) => {
  await signUpAsNewUser(page, request);
  await page.route(/:8333\//, (route) => route.abort());
  await choose(page, "talk.wav", wav(32_044));
  await expect(page.getByText("The upload was interrupted.")).toBeVisible();

  await page.unroute(/:8333\//);
  await choose(page, "talk.wav", wav(32_044));
  await expect(page.getByText("talk.wav was uploaded.", { exact: false })).toBeVisible();
});

test("a short outage after the file has arrived does not waste the upload", async ({
  page,
  request,
}) => {
  await signUpAsNewUser(page, request);
  let failures = 0;
  // Server actions are POST requests to the page: the first starts the upload, the next finish it.
  await page.route("**/files", async (route) => {
    const isFinish = /^\["[0-9a-f-]{36}"\]$/.test(route.request().postData() ?? "");
    if (isFinish && failures < 2) {
      failures += 1;
      await route.abort();
    } else await route.continue();
  });

  await choose(page, "talk.wav", wav(32_044));

  await expect(page.getByText("talk.wav was uploaded.", { exact: false })).toBeVisible();
  expect(failures).toBe(2);
});

test("a file that cannot be transcribed says why", async ({ page, request }) => {
  await signUpAsNewUser(page, request);

  await choose(page, "too long.wav", wav(1_000_000, 8_000));
  await expect(page.getByRole("row", { name: /too long\.wav/ })).toContainText(
    "This recording is too long. The limit is 1 minute.",
    { timeout: 20_000 },
  );

  await choose(page, "damaged.mp3", Buffer.from("ID3" + "x".repeat(500)));
  await expect(page.getByRole("row", { name: /damaged\.mp3/ })).toContainText(
    "It may be damaged.",
    { timeout: 20_000 },
  );
});

test("a user opens, plays, renames, downloads and deletes a file", async ({ page, request }) => {
  await signUpAsNewUser(page, request);
  await choose(page, "talk.wav", wav(320_044));
  const row = page.getByRole("row", { name: /talk\.wav/ });
  await expect(row).toContainText("#1");
  await expect(row).toContainText("Ready to transcribe", { timeout: 20_000 });

  await row.getByRole("link", { name: "talk.wav" }).click();
  await expect(page.getByRole("heading", { name: "talk.wav" })).toBeVisible();
  const player = page.getByLabel("Recording: talk.wav");
  // Jumps into the middle and plays on from there, as someone checking a word would.
  const position = await player.evaluate(async (audio: HTMLAudioElement) => {
    audio.muted = true;
    audio.currentTime = 5;
    await audio.play();
    await new Promise((resolve) => setTimeout(resolve, 1_000));
    return audio.currentTime;
  });
  expect(position).toBeGreaterThan(5.2);
  expect(position).toBeLessThan(8);

  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download recording" }).click();
  expect((await download).suggestedFilename()).toBe("talk.wav");

  await page.getByLabel("Name").fill("Interview with Jane");
  await page.getByRole("button", { name: "Rename" }).click();
  await expect(page.getByRole("heading", { name: "Interview with Jane" })).toBeVisible();

  await page.getByRole("button", { name: "Delete Interview with Jane" }).click();
  await page.getByRole("button", { name: "Keep it" }).click();
  await expect(page.getByRole("heading", { name: "Interview with Jane" })).toBeVisible();
  const address = page.url();
  await page.getByRole("button", { name: "Delete Interview with Jane" }).click();
  await page.getByRole("button", { name: "Delete for good" }).click();
  await expect(page.getByText("You have no files yet.")).toBeVisible();
  await page.goto(address);
  await expect(page.getByRole("heading", { name: "File not found" })).toBeVisible();
});

test("an upload can be cancelled", async ({ page, request }) => {
  await signUpAsNewUser(page, request);
  await page.route(/:8333\//, () => {}); // never answers

  await choose(page, "mistake.wav", wav(32_044));
  await page.getByRole("button", { name: "Cancel upload" }).click();

  await expect(page.getByText("The upload of mistake.wav was cancelled.")).toBeVisible();
  await expect(page.getByText("You have no files yet.")).toBeVisible();
});

test("deleting from the list says so and keeps the other files", async ({ page, request }) => {
  await signUpAsNewUser(page, request);
  for (const name of ["one.wav", "two.wav"]) {
    await choose(page, name, wav(32_044));
    await expect(page.getByRole("row", { name: new RegExp(name) })).toBeVisible();
  }

  await page.setViewportSize({ width: 320, height: 700 }); // a small phone
  await page.getByRole("button", { name: "Delete one.wav" }).click();
  await expect(page.getByRole("button", { name: "Delete for good" })).toBeInViewport({ ratio: 1 });
  await page.getByRole("button", { name: "Delete for good" }).click();

  await expect(page.getByText("one.wav was deleted.")).toBeFocused();
  await expect(page.getByRole("row", { name: /one\.wav/ })).toBeHidden();
  await expect(page.getByRole("row", { name: /two\.wav/ })).toContainText("#2");
});

test("the recording can be loaded again after the connection was lost", async ({
  page,
  request,
}) => {
  await signUpAsNewUser(page, request);
  await choose(page, "talk.wav", wav(320_044));
  await expect(page.getByRole("row", { name: /talk\.wav/ })).toContainText("Ready to transcribe", {
    timeout: 20_000,
  });
  await page.route(/:8333\//, (route) => route.abort());
  await page.getByRole("link", { name: "talk.wav" }).click();
  await expect(page.getByText("The recording stopped loading.")).toBeVisible();

  await page.unroute(/:8333\//);
  await page.getByRole("button", { name: "Try again" }).click();

  const player = page.getByLabel("Recording: talk.wav");
  await expect.poll(() => player.evaluate((a: HTMLAudioElement) => a.duration)).toBeGreaterThan(9);
});

test("a user transcribes two files and reads both", async ({ page, request }) => {
  test.setTimeout(60_000); // two uploads and two transcriptions, one after the other
  await signUpAsNewUser(page, request);
  const row = (name: string) => page.getByRole("row", { name: new RegExp(name) });
  for (const name of ["one.wav", "two.wav"]) {
    await choose(page, name, wav(320_044));
    await expect(row(name)).toContainText("Ready to transcribe", { timeout: 20_000 });
  }

  await page.getByRole("button", { name: "Transcribe: one.wav" }).dblclick();
  // Nothing is reloaded by hand from here on.
  await expect(row("one.wav")).toContainText(/Queued|Transcribing/);
  await page.getByRole("button", { name: "Transcribe: two.wav" }).click();

  for (const name of ["one.wav", "two.wav"]) {
    await expect(row(name)).toContainText("Transcribed", { timeout: 30_000 });
  }
  for (const name of ["one.wav", "two.wav"]) {
    await page.getByRole("link", { name }).click();
    const transcript = page.getByRole("region", { name: "Transcript" });
    await expect(transcript).toContainText("Test transcript.");
    await expect(transcript.getByRole("listitem").first()).toContainText("Speaker 1 0:00");
    await expect(transcript.getByRole("listitem").nth(1)).toContainText("Speaker 2");
    await expect(transcript).toContainText("This is a test transcript, not what was really said.");
    await page.getByRole("link", { name: "All files" }).click();
  }
});

test("a failed transcription says why and can be tried again", async ({ page, request }) => {
  await signUpAsNewUser(page, request);
  await choose(page, "short.wav", wav(16_044)); // half a second, which the test engine refuses
  const row = page.getByRole("row", { name: /short\.wav/ });
  await expect(row).toContainText("Ready to transcribe", { timeout: 20_000 });
  await page.getByRole("link", { name: "short.wav" }).click();
  const transcript = page.getByRole("region", { name: "Transcript" });
  const retry = page.getByRole("button", { name: "Try again: short.wav" });

  await page.getByRole("button", { name: "Transcribe: short.wav" }).click();
  await expect(transcript).toContainText("This recording is too short", { timeout: 20_000 });
  await retry.click();

  await expect(transcript).toContainText("We are working on it.");
  await expect(retry).toBeVisible({ timeout: 20_000 });
});
