"use client";

import { type ChangeEvent, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";

import type { components } from "@/lib/api/schema";
import { readableDuration } from "@/lib/duration";
import { readableSize } from "@/lib/file-size";

import { deleteFile, finishUpload, startUpload } from "./actions";
import { sendFile } from "./send-file";

type Rules = components["schemas"]["UploadRules"];

const INTERRUPTED = "The upload was interrupted. Check your connection and try again.";

const RETRY_AFTER_MS = [1_000, 3_000, 6_000];

/** Tries several times: the whole file has arrived, so a short outage must not waste it. */
async function finish(id: string): Promise<string | null> {
  for (const wait of RETRY_AFTER_MS) {
    const result = await finishUpload(id).catch(() => null);
    if (result && !result.temporary) return result.error;
    await new Promise((resolve) => setTimeout(resolve, wait));
  }
  return (await finishUpload(id)).error;
}

/** If even this fails, nothing of the file is on screen, and the clean-up will find it. */
async function cancel(id: string): Promise<void> {
  for (const wait of [0, ...RETRY_AFTER_MS]) {
    await new Promise((resolve) => setTimeout(resolve, wait));
    if ((await deleteFile(id).catch(() => INTERRUPTED)) === null) return;
  }
}

export function Uploader({ rules }: { rules: Rules }) {
  const [current, setCurrent] = useState<{ name: string; percent: number } | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const cancelling = useRef<AbortController>(null);

  const isUploading = current !== null;
  useEffect(() => {
    if (!isUploading) return;
    // The browser asks before the page is closed.
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [isUploading]);

  const types = rules.file_types.map((type) => type.toUpperCase()).join(", ");
  const limit = readableSize(rules.max_bytes);

  /** Returns the message to show, or null if the file was uploaded. */
  async function upload(file: File, signal: AbortSignal): Promise<string | null> {
    const extension = file.name.split(".").pop()?.toLowerCase();
    if (!rules.file_types.some((type) => type === extension)) {
      return `This type of file is not supported. Use one of these: ${types}.`;
    }
    if (file.size > rules.max_bytes) return `This file is too large. The limit is ${limit}.`;
    if (file.size === 0) return "This file is empty.";

    const showProgress = (percent: number) => setCurrent({ name: file.name, percent });
    showProgress(0);
    const started = await startUpload(file.name, file.size);
    if ("error" in started) return started.error;
    const { id } = started.upload;
    const arrived = !signal.aborted && (await sendFile(file, started.upload, showProgress, signal));
    if (signal.aborted) {
      void cancel(id);
      return null;
    }
    return arrived ? finish(id) : INTERRUPTED;
  }

  async function onChoose(event: ChangeEvent<HTMLInputElement>) {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (!file) return;

    setError("");
    setNotice("");
    // A server action rejects when our own server cannot be reached.
    const { signal } = (cancelling.current = new AbortController());
    const problem = await upload(file, signal).catch(() => INTERRUPTED);
    // Drawn at once, because a disabled field cannot take the keyboard focus back.
    flushSync(() => setCurrent(null));
    if (document.activeElement === document.body) input.focus();
    if (signal.aborted) setNotice(`The upload of ${file.name} was cancelled.`);
    else if (problem) setError(`${file.name}: ${problem}`);
    else setNotice(`${file.name} was uploaded.`);
    input.value = ""; // so the same file can be chosen again
  }

  return (
    <section className="card stack upload" aria-label="Upload">
      <div className="field">
        <label htmlFor="file">Upload an audio or video file</label>
        <input
          id="file"
          type="file"
          accept={rules.file_types.map((type) => `.${type}`).join(",")}
          aria-describedby="file-hint"
          onChange={onChoose}
          disabled={current !== null}
        />
        <p id="file-hint" className="hint">
          {types}. Up to {limit} and {readableDuration(rules.max_seconds)}.
        </p>
      </div>
      {current && (
        <div className="field">
          <label htmlFor="progress" className="address">
            {current.percent < 100 ? `Uploading ${current.name}` : `Checking ${current.name}`}
          </label>
          <progress id="progress" max={100} value={current.percent} />
          <div className="progress-line">
            <span className="hint">{current.percent}%</span>
            {current.percent < 100 && (
              <button
                type="button"
                className="button secondary"
                onClick={() => cancelling.current?.abort()}
              >
                Cancel upload
              </button>
            )}
          </div>
        </div>
      )}
      {/* Always present, so screen readers announce the messages when they appear. */}
      <p className="error address" aria-live="polite">
        {error}
      </p>
      <p className="notice address" aria-live="polite">
        {notice}
      </p>
    </section>
  );
}
