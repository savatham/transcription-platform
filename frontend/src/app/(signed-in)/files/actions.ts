"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { getApiClient } from "@/lib/api/client";
import { errorFrom } from "@/lib/api/error";
import type { components } from "@/lib/api/schema";

import { countChecking } from "./status";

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

/** Also cancels an upload. Returns the message to show if it fails. */
export async function deleteFile(id: string): Promise<string | null> {
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const params = { path: { file_id: id } };
    const result = await api.DELETE("/api/v1/files/{file_id}", { params });
    // Already deleted, for example in another tab: that is what was asked for.
    return result.response.status === 404 ? undefined : result.error;
  });
  if (!error) revalidatePath("/files");
  return error;
}

export async function deleteFileAndLeave(id: string): Promise<string | null> {
  const error = await deleteFile(id);
  if (error) return error;
  redirect("/files");
}

export type PlayerLinks = { sound: string; video: string | null };

export type RenameState = { title: string; error: string; saved: boolean };

export async function renameFile(
  id: string,
  _previous: RenameState,
  form: FormData,
): Promise<RenameState> {
  const title = String(form.get("title") ?? "");
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const params = { path: { file_id: id } };
    return (await api.PATCH("/api/v1/files/{file_id}", { params, body: { title } })).error;
  });
  if (error) return { title, error, saved: false };
  revalidatePath("/files", "layout");
  return { title, error: "", saved: true };
}

/** Whether a file on this page of the list has been checked meanwhile. False if we cannot tell. */
export async function hasListChanged(
  query: { limit: number; offset: number },
  checking: number,
): Promise<boolean> {
  const api = await getApiClient();
  const { data } = await api.GET("/api/v1/files", { params: { query } });
  return data !== undefined && countChecking(data.items) !== checking;
}

export async function isChecked(id: string): Promise<boolean> {
  const api = await getApiClient();
  const params = { path: { file_id: id } };
  const { data } = await api.GET("/api/v1/files/{file_id}", { params });
  return data !== undefined && data.status !== "checking";
}

/** New links for the player, because links expire. Null if there are none. */
export async function getPlayerLinks(id: string): Promise<PlayerLinks | null> {
  const api = await getApiClient();
  const params = { path: { file_id: id } };
  const { data } = await api.GET("/api/v1/files/{file_id}/links", { params });
  return data?.sound_url ? { sound: data.sound_url, video: data.video_url } : null;
}
