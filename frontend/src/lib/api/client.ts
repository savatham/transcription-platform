import { connection } from "next/server";
import createClient, { type Client } from "openapi-fetch";

import type { paths } from "./schema";

/**
 * Typed client for calling the backend from server code. The only place that creates the
 * openapi-fetch client.
 *
 * Next.js may merge identical GETs made while rendering one page, even if each passes its own
 * `signal`; the first call's timeout then applies to all of them.
 */
export async function getApiClient(): Promise<Client<paths>> {
  // Read the URL per request, not at build time, so one image works in every environment.
  await connection();
  return createClient<paths>({
    baseUrl: process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000",
  });
}
