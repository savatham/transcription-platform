import type { Metadata } from "next";
import Link from "next/link";

import { getApiClient } from "@/lib/api/client";
import { clockTime } from "@/lib/duration";
import { readableSize } from "@/lib/file-size";
import { countMinutes } from "@/lib/minutes";
import { requireUser } from "@/lib/session";

import { loadMinutes } from "../minutes/load";
import { deleteFile, hasListChanged, startTranscription } from "./actions";
import { AutoRefresh } from "./auto-refresh";
import { DeleteButton } from "./delete-button";
import { DeletionNotice } from "./deletion-notice";
import { loadFiles, snapshot } from "./load";
import { LocalTime } from "./local-time";
import { isMoving, Status } from "./status";
import { TranscribeButton } from "./transcribe-button";
import { Uploader } from "./uploader";

export const metadata: Metadata = { title: "Your files" };

const PAGE_SIZE = 50;

export default async function FilesPage({ searchParams }: PageProps<"/files">) {
  await requireUser();
  const asked = Math.floor(Number((await searchParams).page));
  const page = asked >= 1 && asked <= 10_000 ? asked : 1;

  const api = await getApiClient();
  const query = { limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE };
  const [rules, files, minutes] = await Promise.all([
    api.GET("/api/v1/files/upload-rules"),
    loadFiles(query),
    loadMinutes(),
  ]);
  if (!rules.data || !files) throw new Error("Could not load the files");
  const moving = files.items.some((file) => isMoving(file.progress));
  const hasOlder = page * PAGE_SIZE < files.total;

  return (
    <>
      <h1>Your files</h1>
      <p className="balance">
        <strong>{countMinutes(minutes.balance)}</strong> left.{" "}
        <Link href="/minutes">{minutes.test_payment ? "Get more minutes" : "Your minutes"}</Link>
      </p>
      <Uploader rules={rules.data} />
      {moving && (
        <AutoRefresh hasChanged={hasListChanged.bind(null, query, snapshot(files.items))} />
      )}
      <DeletionNotice>
        {files.items.length > 0 ? (
          <FileTable
            files={files.items}
            balance={minutes.balance}
            canGetMore={minutes.test_payment !== null}
          />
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

type ListedFile = NonNullable<Awaited<ReturnType<typeof loadFiles>>>["items"][number];

type TableProps = { files: ListedFile[]; balance: number; canGetMore: boolean };

function FileTable({ files, balance, canGetMore }: TableProps) {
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
                <Status progress={file.progress} />
              </td>
              <td>{file.duration_seconds === null ? "–" : clockTime(file.duration_seconds)}</td>
              <td>{readableSize(file.size_bytes)}</td>
              <td>
                <LocalTime iso={file.uploaded_at} />
              </td>
              <td className="row-actions">
                <TranscribeButton
                  title={file.title}
                  progress={file.progress}
                  minutes={file.transcription_minutes ?? 0}
                  balance={balance}
                  canGetMore={canGetMore}
                  action={startTranscription.bind(null, file.id)}
                />
                <DeleteButton title={file.title} action={deleteFile.bind(null, file.id)} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
