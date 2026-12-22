import { connection } from "next/server";

const TIMEOUT_MS = 2500;

/**
 * Reports whether the backend answers its liveness check. Never throws: an unreachable,
 * slow or failing API is an expected state that the page shows to the user.
 */
export async function isApiHealthy(): Promise<boolean> {
  // Read the URL per request, not at build time, so one image works in every environment.
  await connection();
  const baseUrl = process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000";

  try {
    const response = await fetch(`${baseUrl}/api/v1/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    return response.ok;
  } catch (error) {
    // One line, not a stack trace: the container health check repeats this while the API is down.
    const reason = error instanceof Error ? (error.cause ?? error) : error;
    console.error(`API health check failed: ${String(reason)}`);
    return false;
  }
}
