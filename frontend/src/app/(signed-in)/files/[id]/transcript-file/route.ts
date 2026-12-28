import type { NextRequest } from "next/server";

import { getApiClient } from "@/lib/api/client";

const FORMATS = ["txt", "docx", "pdf"] as const;

/** Passes the file on from the API, which browsers cannot reach themselves. */
export async function GET(
  request: NextRequest,
  { params }: RouteContext<"/files/[id]/transcript-file">,
) {
  const asked = request.nextUrl.searchParams;
  const format = FORMATS.find((known) => known === asked.get("format"));
  if (!format) return new Response(null, { status: 404 });

  const api = await getApiClient();
  const { data, error, response } = await api.GET(
    "/api/v1/files/{file_id}/transcription/document",
    {
      params: {
        path: { file_id: (await params).id },
        query: {
          format,
          speakers: asked.get("speakers") !== "false",
          times: asked.get("times") !== "false",
        },
      },
      parseAs: "blob",
    },
  );
  if (!data) return Response.json(error, { status: response.status });
  const headers = new Headers({ "Cache-Control": "private, no-store" });
  for (const name of ["Content-Type", "Content-Disposition"]) {
    headers.set(name, response.headers.get(name) ?? "");
  }
  return new Response(data as Blob, { headers });
}
