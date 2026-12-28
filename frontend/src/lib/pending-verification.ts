import { cookies, headers } from "next/headers";

const COOKIE = "verification";
const ONE_HOUR = 60 * 60;

/** A code was sent to `email`; `id` ties the code to this browser. */
export type PendingVerification = { id: string; email: string };

export async function savePendingVerification(pending: PendingVerification): Promise<void> {
  // A cookie, so the page survives a reload and nothing private is in its address.
  (await cookies()).set(COOKIE, JSON.stringify(pending), {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    secure: (await headers()).get("x-forwarded-proto") === "https",
    maxAge: ONE_HOUR,
  });
}

export async function getPendingVerification(): Promise<PendingVerification | null> {
  try {
    const value: unknown = JSON.parse((await cookies()).get(COOKIE)?.value ?? "null");
    const { id, email } = (value ?? {}) as Partial<PendingVerification>;
    return typeof id === "string" && typeof email === "string" ? { id, email } : null;
  } catch {
    return null; // Not ours, or damaged: the same as having none.
  }
}

export async function clearPendingVerification(): Promise<void> {
  (await cookies()).delete(COOKIE);
}
