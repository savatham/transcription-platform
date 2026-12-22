import { expect, test } from "@playwright/test";

test("a visitor sees that the API is healthy", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Transcription platform" })).toBeVisible();
  await expect(page.getByText("API is healthy")).toBeVisible();
});
