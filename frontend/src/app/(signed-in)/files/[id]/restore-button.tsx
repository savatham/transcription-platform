"use client";

import { useRef, useState, useTransition } from "react";

import { UNREACHABLE } from "@/lib/api/error";

import { Icon } from "./line-icon";

type Props = {
  isEdited: boolean;
  /** Returns the message to show if it fails. */
  action: () => Promise<string | null>;
};

/** Asks first, because the corrections cannot be brought back. */
export function RestoreButton({ isEdited, action }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  const [pending, startTransition] = useTransition();

  const confirm = () =>
    startTransition(async () => {
      const problem = await action().catch(() => UNREACHABLE);
      setError(problem ?? "");
      if (!problem) dialog.current?.close();
      // Browsers let people close any dialog by pressing Escape twice.
      else if (!dialog.current?.open) dialog.current?.showModal();
    });

  return (
    <>
      <button
        type="button"
        className="tool"
        aria-label="Restore original"
        title="Restore original"
        aria-disabled={!isEdited}
        onClick={() => {
          if (!isEdited) return;
          setError("");
          dialog.current?.showModal();
        }}
      >
        <Icon shape="restore" />
        Original
      </button>
      <dialog
        ref={dialog}
        className="card"
        aria-labelledby="restore"
        onCancel={(event) => {
          if (pending) event.preventDefault();
        }}
      >
        <div className="stack">
          <h2 id="restore">Restore the original?</h2>
          <p>
            All corrections and speaker names in this transcript will be lost. This cannot be
            undone.
          </p>
          <p className="error" aria-live="polite">
            {error}
          </p>
          <div className="dialog-actions">
            <button
              type="button"
              className="button secondary"
              onClick={() => dialog.current?.close()}
              disabled={pending}
            >
              Keep my corrections
            </button>
            <button type="button" className="button danger" onClick={confirm} disabled={pending}>
              {pending ? "Restoring…" : "Restore"}
            </button>
          </div>
        </div>
      </dialog>
    </>
  );
}
