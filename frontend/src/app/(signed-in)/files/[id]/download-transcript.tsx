"use client";

import { type KeyboardEvent, useEffect, useRef, useState } from "react";

import { UNREACHABLE } from "@/lib/api/error";

import { Icon } from "./line-icon";

const FORMATS = [
  { format: "txt", name: "Text" },
  { format: "pdf", name: "PDF" },
  { format: "docx", name: "Word" },
];

type Props = {
  id: string;
  /** Saves the latest corrections. False if that did not work. */
  saveFirst: () => Promise<boolean>;
  hasRecording: boolean;
};

/** A button that opens the choices. */
export function DownloadMenu(props: Props) {
  const menu = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    const close = (event: Event) => {
      if (menu.current && !menu.current.contains(event.target as Node)) menu.current.open = false;
    };
    window.addEventListener("pointerdown", close);
    return () => window.removeEventListener("pointerdown", close);
  }, []);

  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Escape" || !menu.current?.open) return;
    event.stopPropagation(); // elsewhere this key plays the recording
    menu.current.open = false;
    menu.current.querySelector("summary")?.focus();
  };

  return (
    <details ref={menu} className="menu" onKeyDown={onKeyDown}>
      <summary className="tool" role="button">
        <Icon shape="download" />
        Download
      </summary>
      <div className="menu-content stack">
        <DownloadTranscript {...props} />
        {props.hasRecording && (
          <a className="button secondary" href={`/files/${props.id}/download`}>
            Download recording
          </a>
        )}
      </div>
    </details>
  );
}

function DownloadTranscript({ id, saveFirst }: Props) {
  const [speakers, setSpeakers] = useState(true);
  const [times, setTimes] = useState(true);
  const [preparing, setPreparing] = useState("");
  const [error, setError] = useState("");

  async function download(format: string) {
    if (preparing) return;
    setPreparing(format);
    setError("");
    const options = new URLSearchParams({ format, speakers: `${speakers}`, times: `${times}` });
    const isSaved = await saveFirst();
    const problem = isSaved
      ? await save(`/files/${id}/transcript-file?${options}`)
      : "Your latest corrections are not saved yet, so they would be missing in the file.";
    setError(problem ?? "");
    setPreparing("");
  }

  return (
    <fieldset className="downloads">
      <legend>Download transcript</legend>
      <div className="choices">
        <label>
          <input
            type="checkbox"
            checked={speakers}
            onChange={(event) => setSpeakers(event.target.checked)}
          />{" "}
          Speaker names
        </label>
        <label>
          <input
            type="checkbox"
            checked={times}
            onChange={(event) => setTimes(event.target.checked)}
          />{" "}
          Times
        </label>
      </div>
      <div className="choices">
        {FORMATS.map(({ format, name }) => (
          <button
            key={format}
            type="button"
            className="button secondary"
            // Not `disabled`, which would take the keyboard's place on the page away.
            aria-disabled={preparing !== ""}
            onClick={() => download(format)}
          >
            {name}
          </button>
        ))}
        <span role="status">{preparing && "Preparing…"}</span>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </fieldset>
  );
}

/** Returns the message to show if it fails. */
async function save(address: string): Promise<string | null> {
  try {
    const answer = await fetch(address);
    if (!answer.ok) {
      const body = await answer.json().catch(() => null);
      return body?.error?.message ?? UNREACHABLE;
    }
    const name = answer.headers.get("Content-Disposition")?.split("filename*=UTF-8''")[1];
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await answer.blob());
    link.download = decodeURIComponent(name ?? "Transcript");
    link.click();
    // Some browsers only start reading a moment later.
    setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
    return null;
  } catch {
    return UNREACHABLE;
  }
}
