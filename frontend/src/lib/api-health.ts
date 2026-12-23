import { getApiClient } from "./api/client";

const TIMEOUT_MS = 2500;

/**
 * Reports whether the backend answers its liveness check. Never throws: an unreachable,
 * slow or failing API is an expected state that the page shows to the user.
 */
export async function isApiHealthy(): Promise<boolean> {
  // Outside the try: Next.js uses exceptions here to mark the page as rendered per request.
  const api = await getApiClient();

  try {
    const { response } = await api.GET("/api/v1/health", {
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
