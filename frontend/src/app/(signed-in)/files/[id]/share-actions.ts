"use server";

import { getApiClient } from "@/lib/api/client";
import { errorFrom, UNREACHABLE } from "@/lib/api/error";
import type { components } from "@/lib/api/schema";

export type ShareRequest = components["schemas"]["ShareRequest"];
export type Share = components["schemas"]["ShareResponse"] & { hasEnded: boolean };
/** Whom the file is shared with now, or the message to show. */
export type SharesResult = { shares: Share[] } | { error: string };

export async function loadShares(id: string): Promise<SharesResult> {
  let shares: Share[] | undefined;
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const params = { path: { file_id: id } };
    const { data, error } = await api.GET("/api/v1/files/{file_id}/shares", { params });
    shares = data?.items.map((share) => ({
      ...share,
      hasEnded: share.expires_at !== null && new Date(share.expires_at) <= new Date(),
    }));
    return error;
  });
  return shares ? { shares } : { error: error ?? UNREACHABLE };
}

/** Also changes how it is shared with someone. */
export async function shareFile(id: string, body: ShareRequest): Promise<SharesResult> {
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const params = { path: { file_id: id } };
    return (await api.POST("/api/v1/files/{file_id}/shares", { params, body })).error;
  });
  return error ? { error } : loadChanged(id);
}

export async function stopSharing(id: string, shareId: string): Promise<SharesResult> {
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const params = { path: { file_id: id, share_id: shareId } };
    return (await api.DELETE("/api/v1/files/{file_id}/shares/{share_id}", { params })).error;
  });
  return error ? { error } : loadChanged(id);
}

async function loadChanged(id: string): Promise<SharesResult> {
  const result = await loadShares(id);
  if ("shares" in result) return result;
  return { error: "This was saved, but the list is not up to date. Please open it again." };
}
