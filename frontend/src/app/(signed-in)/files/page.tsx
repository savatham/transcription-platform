import type { Metadata } from "next";
import Link from "next/link";

import { getApiClient } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { clockTime } from "@/lib/duration";
import { readableSize } from "@/lib/file-size";
import { requireUser } from "@/lib/session";

import { deleteFile, hasListChanged } from "./actions";
import { AutoRefresh } from "./auto-refresh";
import { DeleteButton } from "./delete-button";
import { DeletionNotice } from "./deletion-notice";
import { LocalTime } from "./local-time";
import { countChecking, Status } from "./status";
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
  const checking = countChecking(files.data.items);
  const hasOlder = page * PAGE_SIZE < files.data.total;

  return (
    <>
      <h1>Your files</h1>
      <Uploader rules={rules.data} />
      {checking > 0 && <AutoRefresh hasChanged={hasListChanged.bind(null, query, checking)} />}
      <DeletionNotice>
        {files.data.items.length > 0 ? (
          <FileTable files={files.data.items} />
        ) : (
          <div className="card empty">
            <p>{page > 1 ? "There are no files on this page." : "You have no files yet."}</p>
          </div>
        )}
      </DeletionNotice>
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
            <th scope="col">No.</th>
            <th scope="col">Name</th>
            <th scope="col">Status</th>
            <th scope="col">Length</th>
            <th scope="col">Size</th>
            <th scope="col">Uploaded</th>
            <th scope="col">
              <span className="for-screen-readers">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {files.map((file) => (
            <tr key={file.id}>
              <td>#{file.number}</td>
              <td className="name">
                <Link href={`/files/${file.id}`}>{file.title}</Link>
                {file.problem && <p className="error">{file.problem}</p>}
              </td>
              <td>
                <Status status={file.status} />
              </td>
              <td>{file.duration_seconds === null ? "–" : clockTime(file.duration_seconds)}</td>
              <td>{readableSize(file.size_bytes)}</td>
              <td>
                <LocalTime iso={file.uploaded_at} />
              </td>
              <td>
                <DeleteButton title={file.title} action={deleteFile.bind(null, file.id)} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
