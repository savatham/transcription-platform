import { expect, type Page, test } from "@playwright/test";

import {
  askForAccount,
  codeSentTo,
  enterCode,
  newEmail,
  signIn,
} from "./accounts";

const files = (page: Page) => page.getByRole("heading", { name: "Your files" });

test("a visitor proves their email, signs out and signs in again", async ({
  page,
  context,
  request,
}) => {
  const email = newEmail();
  await page.goto("/");
  await page.getByRole("link", { name: "Create an account" }).click();
  await askForAccount(page, email);

  await expect(
    page.getByRole("heading", { name: "Check your email" }),
  ).toBeVisible();
  await expect(page.getByText(email)).toBeVisible();
  await enterCode(page, "12");
  await expect(page.getByText("That code is not correct.")).toBeVisible();
  await enterCode(page, await codeSentTo(request, email));
  await expect(files(page)).toBeVisible();
  await expect(page.getByText(email)).toBeVisible();

  const oldCookies = await context.cookies();
  // Scripts and other sites must not be able to use the session.
  expect(oldCookies).toContainEqual(
    expect.objectContaining({
      name: "session",
      httpOnly: true,
      sameSite: "Lax",
    }),
  );
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();

  // A copy of the old session must be useless after signing out.
  await context.addCookies(oldCookies);
  await page.goto("/files");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();

  await signIn(page, email, "not the password");
  await expect(
    page.getByText("The email or password is not correct."),
  ).toBeVisible();
  await expect(page.getByLabel("Email")).toHaveValue(email);
  await signIn(page, email);
  await expect(files(page)).toBeVisible();
});

test("without the code there is no account", async ({ page }) => {
  const email = newEmail();
  await page.goto("/sign-up");
  await askForAccount(page, email);
  await expect(
    page.getByRole("heading", { name: "Check your email" }),
  ).toBeVisible();

  await page.goto("/files");
  await expect(page).toHaveURL(/\/sign-in$/);
  await signIn(page, email);
  await expect(
    page.getByText("The email or password is not correct."),
  ).toBeVisible();
});

test("a visitor can ask for a new code", async ({ page, request }) => {
  const email = newEmail();
  await page.goto("/sign-up");
  await askForAccount(page, email);
  const first = await codeSentTo(request, email);

  await page.getByRole("button", { name: "send a new code" }).click();
  await expect(page.getByText("We sent a new code.")).toBeVisible();
  const second = await codeSentTo(request, email, 2);
  test.skip(first === second, "one in a million: both codes are the same");
  await enterCode(page, first);
  await expect(page.getByText("That code is not correct.")).toBeVisible();
  await enterCode(page, second);
  await expect(files(page)).toBeVisible();
});

test("a user replaces a forgotten password", async ({ page, request }) => {
  const email = newEmail();
  await page.goto("/sign-up");
  await askForAccount(page, email);
  await enterCode(page, await codeSentTo(request, email));
  await page.getByRole("button", { name: "Sign out" }).click();

  await page.getByRole("link", { name: "Forgot your password?" }).click();
  // The sign-in page also has an email field, so wait for the new page before typing.
  await expect(page.getByRole("heading", { name: "Forgot your password?" })).toBeVisible();
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(
    page.getByRole("heading", { name: "Choose a new password" }),
  ).toBeVisible();
  await page
    .getByLabel("Code from the email")
    .fill(await codeSentTo(request, email, 2));
  await page.getByLabel("Password").fill("a completely new one");
  await page.getByRole("button", { name: "Save password" }).click();
  await expect(files(page)).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await signIn(page, email, "a completely new one");
  await expect(files(page)).toBeVisible();
});

test("signing up explains what is wrong", async ({ page, request }) => {
  const email = newEmail();
  await page.goto("/sign-up");
  await askForAccount(page, email, "too short");
  await expect(
    page.getByText("Use a password of at least 12 characters."),
  ).toBeVisible();

  await askForAccount(page, email);
  await enterCode(page, await codeSentTo(request, email));
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();

  await page.goto("/sign-up");
  await askForAccount(page, email);
  await expect(
    page.getByText("An account with this email already exists."),
  ).toBeVisible();
});

test("a signed-out visitor cannot open private pages", async ({ page }) => {
  await page.goto("/files");

  await expect(page).toHaveURL(/\/sign-in$/);
});
