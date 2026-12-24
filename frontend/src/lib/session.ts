import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";

import { getApiClient, SESSION_COOKIE } from "./api/client";
import type { components } from "./api/schema";

export type User = components["schemas"]["UserResponse"];

/** The signed-in user, or null. Throws if the API cannot answer, so an outage never looks like a sign-out. */
export const getCurrentUser = cache(async (): Promise<User | null> => {
  if (!(await cookies()).has(SESSION_COOKIE)) return null;

  const api = await getApiClient();
  const { data, response } = await api.GET("/api/v1/auth/me");
  if (data) return data;
  if (response.status === 401) return null;
  throw new Error(`Could not check the session: status ${response.status}`);
});

/** Call this in every private page, not only in its layout: layouts do not run on each navigation. */
export async function requireUser(): Promise<User> {
  return (await getCurrentUser()) ?? redirect("/sign-in");
}

/** Passes the session cookie that the API set on to the browser. */
export async function keepSessionCookie(response: Response): Promise<void> {
  const header = response.headers.getSetCookie().find((c) => c.startsWith(`${SESSION_COOKIE}=`));
  if (!header) throw new Error("The API did not start a session");

  const [pair, ...attributes] = header.split(";").map((part) => part.trim());
  const maxAge = attributes.find((a) => a.toLowerCase().startsWith("max-age="));
  (await cookies()).set(SESSION_COOKIE, pair.slice(SESSION_COOKIE.length + 1), {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    secure: attributes.some((a) => a.toLowerCase() === "secure"),
    maxAge: maxAge ? Number(maxAge.split("=")[1]) : undefined,
  });
}
