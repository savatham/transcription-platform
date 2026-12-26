"use client";

import { useRef, useState, useTransition } from "react";

import { UNREACHABLE } from "@/lib/api/error";

import type { Progress } from "./status";

type Props = {
  title: string;
  progress: Progress;
  /** Returns the message to show if it fails. */
  action: () => Promise<string | null>;
};

/** Always on the page, but empty while there is nothing to start. */
export function TranscribeButton({ title, progress, action }: Props) {
  const place = useRef<HTMLDivElement>(null);
  const [error, setError] = useState("");
  const [pending, startTransition] = useTransition();
  const name = progress === "failed" ? "Try again" : "Transcribe";

  const start = () =>
    startTransition(async () => {
      const problem = await action().catch(() => UNREACHABLE);
      setError(problem ?? "");
      // The disabled button loses the keyboard's place on the page. Leave it if the user moved on.
      const active = document.activeElement;
      if (active === document.body || place.current?.contains(active)) {
        place.current?.focus({ preventScroll: true });
      }
    });

  return (
    <div ref={place} tabIndex={-1} className="transcribe">
      {(progress === "ready" || progress === "failed") && (
        <button
          type="button"
          className="button"
          aria-label={`${name}: ${title}`}
          onClick={start}
          disabled={pending}
        >
          {pending ? "Starting…" : name}
        </button>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
