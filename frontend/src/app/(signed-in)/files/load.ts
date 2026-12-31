import { getApiClient } from "@/lib/api/client";

import { type Progress, progressOf } from "./status";

export type PageQuery = { limit: number; offset: number };

export type ListedFile = NonNullable<Awaited<ReturnType<typeof loadFiles>>>["items"][number];

/**
 * One page of the user's own files, or of those that others share with them, with each file's
 * progress. Null if the API does not answer as expected.
 */
export async function loadFiles(
  query: PageQuery,
  list: "/api/v1/files" | "/api/v1/files/shared" = "/api/v1/files",
) {
  const api = await getApiClient();
  const { data: files } = await api.GET(list, { params: { query } });
  if (!files) return null;
  if (files.items.length === 0) return { total: files.total, items: [] };

  const params = { query: { file_id: files.items.map((file) => file.id) } };
  const { data: transcriptions } = await api.GET("/api/v1/transcriptions", { params });
  if (!transcriptions) return null;
  const byFile = new Map(transcriptions.items.map((item) => [item.file_id, item]));
  const items = files.items.map((file) => {
    const transcription = byFile.get(file.id);
    return {
      ...file,
      progress: progressOf(file, transcription),
      problem: file.problem ?? transcription?.problem ?? null,
    };
  });
  return { total: files.total, items };
}

/** Null if the file was never transcribed. */
export async function loadTranscription(id: string) {
  const api = await getApiClient();
  const params = { path: { file_id: id } };
  const { data, response } = await api.GET("/api/v1/files/{file_id}/transcription", { params });
  if (!data && response.status !== 404) {
    throw new Error(`Could not load the transcript: status ${response.status}`);
  }
  return data ?? null;
}

/** Changes whenever any of these files gets further. */
export const snapshot = (files: { id: string; progress: Progress }[]) =>
  files.map((file) => `${file.id} ${file.progress}`).join();
