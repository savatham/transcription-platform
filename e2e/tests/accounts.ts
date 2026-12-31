/** Steps that several tests share: how a person signs up and signs in. */
import { type APIRequestContext, expect, type Page } from "@playwright/test";

const INBOX_URL = process.env.INBOX_URL ?? "http://127.0.0.1:8025";
export const PASSWORD = "correct horse battery";
export const newEmail = () => `e2e-${crypto.randomUUID()}@example.com`;

/** The code in the newest of `count` emails to this address, as a person would read it. */
export async function codeSentTo(
  request: APIRequestContext,
  email: string,
  count = 1,
): Promise<string> {
  const query = { params: { query: `to:"${email}"` } };
  let newest = "";
  await expect(async () => {
    const found = await (
      await request.get(`${INBOX_URL}/api/v1/search`, query)
    ).json();
    expect(found.messages).toHaveLength(count);
    newest = found.messages[0].ID;
  }).toPass({ timeout: 10_000 });
  const message = await (
    await request.get(`${INBOX_URL}/api/v1/message/${newest}`)
  ).json();
  return /Your code is: (\S+)/.exec(message.Text)![1];
}

export async function askForAccount(page: Page, email: string, password = PASSWORD) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Continue" }).click();
}

export async function enterCode(page: Page, code: string) {
  await page.getByLabel("Code from the email").fill(code);
  await page.getByRole("button", { name: "Create account" }).click();
}

export async function signIn(page: Page, email: string, password = PASSWORD) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
}

export async function signUpAsNewUser(page: Page, request: APIRequestContext) {
  const email = newEmail();
  await page.goto("/sign-up");
  await askForAccount(page, email);
  await enterCode(page, await codeSentTo(request, email));
  await expect(page.getByRole("heading", { name: "Your files" })).toBeVisible();
  return email;
}
