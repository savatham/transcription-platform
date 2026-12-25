import type { Metadata } from "next";
import Link from "next/link";

import { getApiClient } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { readableSize } from "@/lib/file-size";
import { requireUser } from "@/lib/session";

import { LocalTime } from "./local-time";
import { Uploader } from "./uploader";

export const metadata: Metadata = { title: "Your files" };

const PAGE_SIZE = 50;

export default async function FilesPage({ searchParams }: PageProps<"/files">) {
  await requireUser();
  const asked = Math.floor(Number((await searchParams).page));
  const page = asked >= 1 && asked <= 10_000 ? asked : 1;

  const api = await getApiClient();
  const query = { limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE };
  const [rules, files] = await Promise.all([
    api.GET("/api/v1/files/upload-rules"),
    api.GET("/api/v1/files", { params: { query } }),
  ]);
  if (!rules.data || !files.data) throw new Error("Could not load the files");
  const hasOlder = page * PAGE_SIZE < files.data.total;

  return (
    <>
      <h1>Your files</h1>
      <Uploader rules={rules.data} />
      {files.data.items.length > 0 ? (
        <FileTable files={files.data.items} />
      ) : (
        <div className="card empty">
          <p>{page > 1 ? "There are no files on this page." : "You have no files yet."}</p>
        </div>
      )}
      {(page > 1 || hasOlder) && (
        <nav className="pages" aria-label="Pages">
          {page > 1 && <Link href={`/files?page=${page - 1}`}>Newer files</Link>}
          {hasOlder && <Link href={`/files?page=${page + 1}`}>Older files</Link>}
        </nav>
      )}
    </>
  );
}

function FileTable({ files }: { files: components["schemas"]["FileResponse"][] }) {
  return (
    <div className="card">
      <table className="files">
        <thead>
          <tr>
            <th scope="col">Name</th>
            <th scope="col">Size</th>
            <th scope="col">Uploaded</th>
          </tr>
        </thead>
        <tbody>
          {files.map((file) => (
            <tr key={file.id}>
              <td>{file.original_filename}</td>
              <td>{readableSize(file.size_bytes)}</td>
              <td>
                <LocalTime iso={file.uploaded_at} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
