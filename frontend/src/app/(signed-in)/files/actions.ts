"use server";

import { revalidatePath } from "next/cache";

import { getApiClient } from "@/lib/api/client";
import { errorFrom } from "@/lib/api/error";
import type { components } from "@/lib/api/schema";

type Upload = components["schemas"]["UploadResponse"];

/** Asks where to send a file. The browser then sends it straight to the storage. */
export async function startUpload(
  filename: string,
  size: number,
): Promise<{ upload: Upload } | { error: string }> {
  let upload: Upload | undefined;
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const body = { filename, size_bytes: size };
    const result = await api.POST("/api/v1/files", { body });
    upload = result.data;
    return result.error;
  });
  return upload ? { upload } : { error: error ?? "The upload could not start. Please try again." };
}

/** Has the file checked and added to the list. Safe to repeat while `temporary` is true. */
export async function finishUpload(
  id: string,
): Promise<{ error: string | null; temporary: boolean }> {
  let temporary = true; // stays true if there is no answer at all
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const params = { path: { file_id: id } };
    const result = await api.POST("/api/v1/files/{file_id}/finish", { params });
    temporary = result.response.status >= 500;
    return result.error;
  });
  if (!error) revalidatePath("/files");
  return { error, temporary: error !== null && temporary };
}
