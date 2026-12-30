import { getApiClient } from "@/lib/api/client";

/** What the user has left. Throws if the API does not answer as expected. */
export async function loadMinutes() {
  const api = await getApiClient();
  const { data, response } = await api.GET("/api/v1/minutes");
  if (!data) throw new Error(`Could not load the minutes: status ${response.status}`);
  return data;
}
