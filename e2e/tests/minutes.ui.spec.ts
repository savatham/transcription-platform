import { expect, type Page, test } from "@playwright/test";

import { signUpAsNewUser } from "./accounts";
import { choose, wav } from "./recordings";
import { button, talk } from "./transcripts";

// docker-compose.e2e.yml gives every account 2 free minutes and allows 120 test minutes a day.

const row = (page: Page, name: string) => page.getByRole("row", { name: new RegExp(name) });

async function upload(page: Page, name: string, content = talk(3)) {
  await choose(page, name, content);
  await expect(row(page, name)).toContainText("Ready to transcribe", { timeout: 20_000 });
}

async function transcribe(page: Page, name: string) {
  await button(page, `Transcribe: ${name}`).click();
  await expect(row(page, name)).toContainText("Transcribed", { timeout: 20_000 });
}

const buy = (page: Page, minutes: number) =>
  page.getByRole("link", { name: `Buy ${minutes} minutes` }).click();

const expectPaid = (page: Page) =>
  expect(page.getByRole("heading", { name: "Payment successful" })).toBeFocused();

test.beforeEach(async ({ page, request }) => {
  test.setTimeout(120_000);
  await signUpAsNewUser(page, request);
});

test("a user uses up the free minutes, adds more and goes on", async ({ page }) => {
  await expect(page.getByText("2 minutes left.")).toBeVisible();
  for (const name of ["one.wav", "two.wav", "three.wav"]) await upload(page, name);
  await expect(row(page, "one.wav")).toContainText("Uses 1 minute. You have 2.");
  await transcribe(page, "one.wav");
  await expect(page.getByText("1 minute left.")).toBeVisible();
  const other = await page.context().newPage();
  await other.goto(page.url());
  await transcribe(page, "two.wav");
  await button(other, "Transcribe: three.wav").click(); // still shows the minutes from before
  await expect(other.getByRole("alert").filter({ hasText: "you have 0" })).toBeVisible();
  await expect(row(other, "three.wav").getByRole("link", { name: "Get more minutes" })).toBeVisible();
  await other.close();

  await expect(row(page, "three.wav")).toContainText("Needs 1 minute. You have 0.");
  await expect(button(page, "Transcribe: three.wav")).toBeHidden();
  await row(page, "three.wav").getByRole("link", { name: "Get more minutes" }).click();
  await expect(page.getByRole("heading", { name: "Your minutes" })).toBeVisible();
  await buy(page, 30);
  await expect(page.getByRole("heading", { name: "Pay by card" })).toBeVisible();
  await expect(page.getByText("No real money is taken.")).toBeVisible();
  await expect(page.getByLabel("Card number")).not.toBeEditable();
  await page.getByLabel("Card that is declined").check();
  await button(page, "Pay ₹149").click();
  await expect(page.getByText("Your card was declined. Nothing was paid.")).toBeVisible();
  await page.getByLabel("Card that is accepted").check();
  await button(page, "Pay ₹149").dblclick(); // pays only once
  await expect(page.getByRole("status")).toHaveText("Processing payment…");
  await expectPaid(page);
  await expect(page.getByText("30 minutes added. You now have 30 minutes.")).toBeVisible();
  await page.getByRole("link", { name: "See your minutes" }).click();
  await expect(page.getByText("You have 30 minutes left.")).toBeVisible();
  await expect(page.getByText("You can add 90 minutes more today.")).toBeVisible();

  await page.getByRole("link", { name: "All files" }).click();
  await page.getByRole("link", { name: "three.wav" }).click();
  await expect(page.getByText("Uses 1 minute. You have 30.")).toBeVisible();
  await button(page, "Transcribe: three.wav").click();
  await expect(page.getByRole("textbox", { name: "Transcript" })).toBeVisible({ timeout: 20_000 });

  await page.goto("/minutes");
  await expect(page.getByText("You have 29 minutes left.")).toBeVisible();
  const history = page.getByRole("table").getByRole("row");
  await expect(history).toHaveCount(6); // with the head
  await expect(history.nth(1)).toContainText("−1");
  await expect(history.nth(1)).toContainText("Transcription: three.wav");
  await expect(history.nth(2)).toContainText("Test payment");
  await expect(history.nth(5)).toContainText("Free minutes");
});

test("a failed transcription gives the minutes back", async ({ page }) => {
  await upload(page, "short.wav", wav(16_044)); // half a second, which the test engine refuses
  await button(page, "Transcribe: short.wav").click();
  await expect(row(page, "short.wav")).toContainText("Failed", { timeout: 20_000 });
  await expect(page.getByText("2 minutes left.")).toBeVisible();

  await button(page, "Delete short.wav").click();
  await button(page, "Delete for good").click();
  await expect(page.getByText("short.wav was deleted.")).toBeVisible();
  await page.goto("/minutes");
  await expect(row(page, "Returned")).toContainText("+1");
  await expect(row(page, "Returned")).toContainText("a deleted file");
});

test("a payment whose answer was lost is not made twice", async ({ page }) => {
  await page.getByRole("link", { name: "Get more minutes" }).click();
  await buy(page, 60);
  let isLost = false;
  await page.route("**/minutes/checkout?*", async (route) => {
    if (isLost || route.request().method() !== "POST") return route.fallback();
    isLost = true;
    await route.fetch(); // the minutes are added
    await route.abort();
  });
  await button(page, "Pay ₹249").click();
  await expect(page.getByText("We can't reach the service right now.")).toBeVisible();
  await page.reload();
  await button(page, "Pay ₹249").click();
  await expectPaid(page);
  await expect(page.getByText("You now have 62 minutes.")).toBeVisible();

  await page.getByRole("link", { name: "See your minutes" }).click();
  await expect(page.getByText("You have 62 minutes left.")).toBeVisible();
  await expect(page.getByText("Available again tomorrow")).toHaveCount(1);
  await page.setViewportSize({ width: 320, height: 700 }); // a small phone
  const isTooWide = () => document.documentElement.scrollWidth > window.innerWidth;
  expect(await page.evaluate(isTooWide)).toBe(false);

  await page.goto("/minutes/checkout?minutes=120"); // from a page that was open before
  await button(page, "Pay ₹449").click();
  await expect(page.getByText("You can add only 60 minutes more today.")).toBeVisible();
  expect(await page.evaluate(isTooWide)).toBe(false);
});
