import { cookies } from "next/headers";
import { connection } from "next/server";
import createClient, { type Client } from "openapi-fetch";

import type { paths } from "./schema";

export const SESSION_COOKIE = "session";

const TIMEOUT_MS = 10_000;

/**
 * Typed client for calling the backend from server code, as the signed-in user if there is one.
 * The only place that creates the openapi-fetch client.
 */
export async function getApiClient(): Promise<Client<paths>> {
  // Read the URL per request, not at build time, so one image works in every environment.
  await connection();
  const session = (await cookies()).get(SESSION_COOKIE)?.value;
  return createClient<paths>({
    baseUrl: process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000",
    headers: session ? { Cookie: `${SESSION_COOKIE}=${session}` } : {},
    // Every call gets an upper time limit. Passing the signal here, and not only inside the
    // request, also stops Next.js from merging identical calls and sharing the first one's limit.
    fetch: (request) =>
      fetch(request, {
        signal: AbortSignal.any([request.signal, AbortSignal.timeout(TIMEOUT_MS)]),
      }),
  });
}
