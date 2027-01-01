import { notFound } from "next/navigation";
import { cache } from "react";

import { getApiClient } from "@/lib/api/client";
import { requireUser } from "@/lib/session";

/** Asks only once for each page. Without access, the page is not found. */
export const getFile = cache(async (id: string) => {
  await requireUser();
  const api = await getApiClient();
  const params = { path: { file_id: id } };
  const { data, response } = await api.GET("/api/v1/files/{file_id}", { params });
  // 422: the address does not contain a file ID at all.
  if (response.status === 404 || response.status === 422) notFound();
  if (!data) throw new Error(`Could not load the file: status ${response.status}`);
  return data;
});
