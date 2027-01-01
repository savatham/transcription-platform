"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { getApiClient } from "@/lib/api/client";
import { errorFrom, UNREACHABLE } from "@/lib/api/error";
import type { components } from "@/lib/api/schema";

import { loadFiles, loadTranscription, type PageQuery, snapshot } from "./load";
import type { SaveResult } from "./[id]/save-queue";
import type { NamesResult } from "./[id]/speakers";
import type { TextChange, Transcription } from "./[id]/text";
import { progressOf } from "./status";

const GONE = "This file was deleted, or is no longer shared with you.";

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

/** Also tries again after a failure. Returns the message to show if it could not start. */
export async function startTranscription(id: string): Promise<string | null> {
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const params = { path: { file_id: id } };
    return (await api.POST("/api/v1/files/{file_id}/transcription", { params })).error;
  });
  // Also after a refusal: the minutes may have been used in another tab.
  if (error !== UNREACHABLE) revalidatePath("/files", "layout");
  return error;
}

/** Saves changes to the text. The page is not loaded again, because that is slow for a long one. */
export async function saveText(id: string, change: TextChange): Promise<SaveResult> {
  let result: SaveResult | undefined;
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const { data, error, response } = await api.PUT(
      "/api/v1/files/{file_id}/transcription/segments",
      { params: { path: { file_id: id } }, body: change },
    );
    if (data) result = { saved: data };
    if (!error) return;
    if (response.status === 409) {
      const newer = await loadTranscription(id);
      if (newer) result = { newer };
    }
    if (response.status === 404) result = { gone: GONE };
    // Signing in again, in another tab, also lets it go on.
    const temporary = response.status >= 500 || response.status === 401;
    result ??= { error: error.error.message, temporary };
    return error;
  });
  return result ?? { error: error ?? UNREACHABLE, temporary: true };
}

/** The newest text, when it was changed somewhere else. Null if that does not work right now. */
export async function loadText(id: string): Promise<Transcription | { gone: string } | null> {
  try {
    return (await loadTranscription(id)) ?? { gone: GONE };
  } catch {
    return null;
  }
}

/** Names speakers. Null takes a name away. */
export async function saveNames(
  id: string,
  names: Record<string, string | null>,
  version: number,
): Promise<NamesResult> {
  let result: NamesResult | undefined;
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const { data, error, response } = await api.PUT(
      "/api/v1/files/{file_id}/transcription/speakers",
      { params: { path: { file_id: id } }, body: { names, version } },
    );
    if (data) result = { speakers: data };
    if (!error) return;
    if (response.status === 409) {
      const newer = (await loadTranscription(id))?.speakers;
      if (newer) result = { newer };
    }
    if (response.status === 404) result = { gone: GONE };
    // Signing in again, in another tab, also lets it go on.
    const temporary = response.status >= 500 || response.status === 401;
    result ??= { error: error.error.message, temporary };
    return error;
  });
  return result ?? { error: error ?? UNREACHABLE, temporary: true };
}

/** Drops all corrections and names, and returns what is left, or the message to show. */
export async function restoreOriginal(
  id: string,
): Promise<{ original: Transcription } | { error: string }> {
  let original: Transcription | null = null;
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const params = { path: { file_id: id } };
    const result = await api.DELETE("/api/v1/files/{file_id}/transcription/edits", { params });
    if (!result.error) original = await loadTranscription(id);
    return result.error;
  });
  return original ? { original } : { error: error ?? UNREACHABLE };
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

/** Whether any file on this page of the list has got further. False if we cannot tell. */
export async function hasListChanged(query: PageQuery, seen: string): Promise<boolean> {
  const files = await loadFiles(query);
  return files !== null && snapshot(files.items) !== seen;
}

export async function hasFileChanged(id: string, seen: string): Promise<boolean> {
  const api = await getApiClient();
  const params = { path: { file_id: id } };
  const { data, response } = await api.GET("/api/v1/files/{file_id}", { params });
  if (!data) return response.status === 404; // deleted in another tab
  return progressOf(data, await loadTranscription(id)) !== seen;
}

/** New links for the player, because links expire. Null if there are none right now. */
export async function getPlayerLinks(id: string): Promise<PlayerLinks | { gone: string } | null> {
  const api = await getApiClient();
  const params = { path: { file_id: id } };
  const { data, response } = await api.GET("/api/v1/files/{file_id}/links", { params });
  if (response.status === 404) return { gone: GONE };
  return data?.sound_url ? { sound: data.sound_url, video: data.video_url } : null;
}
