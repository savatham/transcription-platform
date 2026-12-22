import { expect, test } from "@playwright/test";

test("the API is up and reports healthy", async ({ request }) => {
  const response = await request.get("/api/v1/health");

  expect(response.ok()).toBeTruthy();
  expect(await response.json()).toEqual({ status: "ok" });
});
