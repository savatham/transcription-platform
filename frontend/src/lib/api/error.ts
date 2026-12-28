import type { components } from "./schema";

type ApiError = components["schemas"]["ErrorResponse"];

export const UNREACHABLE = "We can't reach the service right now. Please try again in a moment.";

/** Runs an API call and returns the message to show, or null if it worked. */
export async function errorFrom(call: () => Promise<ApiError | undefined>): Promise<string | null> {
  try {
    return (await call())?.error.message ?? null;
  } catch (error) {
    // Only the kind of error: nothing the user typed may reach the logs.
    console.error(`API request failed: ${error instanceof Error ? error.name : "unknown"}`);
    return UNREACHABLE;
  }
}
