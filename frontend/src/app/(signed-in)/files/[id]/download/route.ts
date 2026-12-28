import { redirect } from "next/navigation";
import type { NextRequest } from "next/server";

import { getApiClient } from "@/lib/api/client";

/** Asks for a new link on every click, because links expire while a page stays open. */
export async function GET(_request: NextRequest, { params }: RouteContext<"/files/[id]/download">) {
  const { id } = await params;
  const api = await getApiClient();
  const path = { file_id: id };
  const { data } = await api.GET("/api/v1/files/{file_id}/links", { params: { path } });
  // Without a link, the file's own page says what is wrong.
  redirect(data?.download_url ?? `/files/${encodeURIComponent(id)}`);
}
