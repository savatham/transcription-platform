"use client";

import { unstable_rethrow } from "next/navigation";
import { useId, useRef, useState, useTransition } from "react";

import { UNREACHABLE } from "@/lib/api/error";

import { useAnnounceDeletion } from "./deletion-notice";

type Props = {
  title: string;
  /** Returns the message to show if it fails. */
  action: () => Promise<string | null>;
};

/** Asks first, because a deleted file cannot be brought back. */
export function DeleteButton({ title, action }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  const [pending, startTransition] = useTransition();
  const announceDeletion = useAnnounceDeletion();
  const headingId = useId();

  const confirm = () =>
    startTransition(async () => {
      const problem = await action().catch((error: unknown) => {
        unstable_rethrow(error); // going to another page also arrives here
        return UNREACHABLE;
      });
      if (problem) {
        setError(problem);
        // Browsers let people close any dialog by pressing Escape twice.
        if (dialog.current && !dialog.current.open) dialog.current.showModal();
      } else {
        dialog.current?.close();
        announceDeletion(title);
      }
    });

  return (
    <>
      <button
        type="button"
        className="button danger"
        aria-label={`Delete ${title}`}
        onClick={() => {
          setError("");
          dialog.current?.showModal();
        }}
      >
        Delete
      </button>
      <dialog
        ref={dialog}
        className="card"
        aria-labelledby={headingId}
        onCancel={(event) => {
          // Closing now would look as if nothing is deleted.
          if (pending) event.preventDefault();
        }}
      >
        <div className="stack">
          <h2 id={headingId}>Delete this file?</h2>
          <p className="address">
            <strong>{title}</strong> and its recording will be deleted for good. This cannot be
            undone.
          </p>
          <p className="error" aria-live="polite">
            {error}
          </p>
          <div className="dialog-actions">
            {/* First, so pressing Enter by habit deletes nothing. */}
            <button
              type="button"
              className="button secondary"
              onClick={() => dialog.current?.close()}
              disabled={pending}
            >
              Keep it
            </button>
            <button type="button" className="button danger" onClick={confirm} disabled={pending}>
              {pending ? "Deleting…" : "Delete for good"}
            </button>
          </div>
        </div>
      </dialog>
    </>
  );
}
