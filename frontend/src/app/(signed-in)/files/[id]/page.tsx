import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { cache } from "react";

import { getApiClient } from "@/lib/api/client";
import { clockTime } from "@/lib/duration";
import { readableSize } from "@/lib/file-size";
import { requireUser } from "@/lib/session";

import { loadMinutes } from "../../minutes/load";
import { deleteFileAndLeave, getPlayerLinks, hasFileChanged, renameFile } from "../actions";
import { AutoRefresh } from "../auto-refresh";
import { DeleteButton } from "../delete-button";
import { loadTranscription } from "../load";
import { LocalTime } from "../local-time";
import { isMoving, progressOf, Status } from "../status";
import { PlaybackProvider, ToolPlace } from "./playback";
import { Player } from "./player";
import { RenameForm } from "./rename-form";
import { ShareButton } from "./share-button";
import { Transcript } from "./transcript";

const getFile = cache(async (id: string) => {
  await requireUser();
  const api = await getApiClient();
  const params = { path: { file_id: id } };
  const { data, response } = await api.GET("/api/v1/files/{file_id}", { params });
  // 422: the address does not contain a file ID at all.
  if (response.status === 404 || response.status === 422) notFound();
  if (!data) throw new Error(`Could not load the file: status ${response.status}`);
  return data;
});

export async function generateMetadata({ params }: PageProps<"/files/[id]">): Promise<Metadata> {
  return { title: (await getFile((await params).id)).title };
}

export default async function FilePage({ params }: PageProps<"/files/[id]">) {
  const file = await getFile((await params).id);
  const [transcription, minutes] = await Promise.all([
    file.status === "ready" ? loadTranscription(file.id) : null,
    loadMinutes(),
  ]);
  const progress = progressOf(file, transcription);
  const isOwner = file.access === "owner";
  const hasText = progress === "transcribed" && (transcription?.segments.length ?? 0) > 0;

  return (
    <PlaybackProvider>
      <p>
        <Link href="/files">All files</Link>
      </p>
      <div className="title-line">
        <h1 className="address">{file.title}</h1>
        {isOwner && file.status !== "refused" && <ShareButton id={file.id} title={file.title} />}
      </div>
      {!isOwner && (
        <p className="address">
          Shared with you by <strong>{file.shared_by}</strong>. You can{" "}
          {file.access === "editor" ? "read and correct it" : "read it"}
          {file.shared_until && (
            <>
              {" "}
              until <LocalTime iso={file.shared_until} />
            </>
          )}
          .
        </p>
      )}
      {isMoving(progress) && (
        <AutoRefresh hasChanged={hasFileChanged.bind(null, file.id, progress)} />
      )}

      {file.status === "ready" && (
        <Recording id={file.id} title={file.title} stay={hasText} isOwner={isOwner} />
      )}
      {file.status === "ready" && (
        <Transcript
          id={file.id}
          title={file.title}
          access={file.access}
          progress={progress}
          minutes={file.transcription_minutes ?? 0}
          balance={minutes.balance}
          canGetMore={minutes.test_payment !== null}
          transcription={transcription}
        />
      )}
      {file.status === "checking" && (
        <p className="card">We are checking this file. You can play it here in a moment.</p>
      )}
      {file.problem && <p className="card error">{file.problem}</p>}

      <section className="card stack" aria-label="Details">
        <dl className="details">
          {file.number !== null && (
            <>
              <dt>File number</dt>
              <dd>#{file.number}</dd>
            </>
          )}
          <dt>Status</dt>
          <dd>
            <Status progress={progress} />
          </dd>
          {file.duration_seconds !== null && (
            <>
              <dt>Length</dt>
              <dd>{clockTime(file.duration_seconds)}</dd>
            </>
          )}
          <dt>Size</dt>
          <dd>{readableSize(file.size_bytes)}</dd>
          <dt>Uploaded</dt>
          <dd>
            <LocalTime iso={file.uploaded_at} />
          </dd>
          {file.original_filename !== null && (
            <>
              <dt>Original file</dt>
              <dd className="address">{file.original_filename}</dd>
            </>
          )}
        </dl>
        {isOwner && (
          <>
            <RenameForm title={file.title} action={renameFile.bind(null, file.id)} />
            <div>
              <DeleteButton title={file.title} action={deleteFileAndLeave.bind(null, file.id)} />
            </div>
          </>
        )}
      </section>
    </PlaybackProvider>
  );
}

type RecordingProps = { id: string; title: string; stay: boolean; isOwner: boolean };

/** `stay` keeps the player in view while the user scrolls through the text. */
async function Recording({ id, title, stay, isOwner }: RecordingProps) {
  const links = await getPlayerLinks(id);
  if (!links) {
    return <p className="card error">We can&apos;t load the recording right now.</p>;
  }
  return (
    <section className={`card stack ${stay ? "sticky-player" : ""}`} aria-label="Recording">
      <Player title={title} initialLinks={links} getLinks={getPlayerLinks.bind(null, id)}>
        {!stay && isOwner && (
          <a className="button secondary" href={`/files/${id}/download`}>
            Download recording
          </a>
        )}
      </Player>
      {stay && <ToolPlace />}
    </section>
  );
}
