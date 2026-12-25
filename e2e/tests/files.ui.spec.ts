import { expect, type Page, test } from "@playwright/test";

import { signUpAsNewUser } from "./accounts";

// docker-compose.e2e.yml lowers the limit to 1 MB.
const wav = (size: number) => {
  const content = Buffer.alloc(size);
  content.write("RIFF", 0);
  content.write("WAVE", 8);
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

  await expect(page.getByText("Team meeting.wav was uploaded.")).toBeVisible();
  await expect(page.getByLabel("Upload an audio or video file")).toBeFocused();
  const row = page.getByRole("row", { name: /Team meeting\.wav/ });
  await expect(row).toContainText("1 MB");
  await expect(row).toContainText(String(new Date().getFullYear()));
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
  await choose(page, "talk.wav", wav(100));
  await expect(page.getByText("The upload was interrupted.")).toBeVisible();

  await page.unroute(/:8333\//);
  await choose(page, "talk.wav", wav(100));
  await expect(page.getByText("talk.wav was uploaded.")).toBeVisible();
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

  await choose(page, "talk.wav", wav(100));

  await expect(page.getByText("talk.wav was uploaded.")).toBeVisible();
  expect(failures).toBe(2);
});
