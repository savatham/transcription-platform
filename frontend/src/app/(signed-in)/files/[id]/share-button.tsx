"use client";

import { type SubmitEvent, useRef, useState, useTransition } from "react";

import { UNREACHABLE } from "@/lib/api/error";

import {
  loadShares,
  type Share,
  shareFile,
  type ShareRequest,
  type SharesResult,
  stopSharing,
} from "./share-actions";
import { ShareList } from "./share-list";

type Role = ShareRequest["role"];

/** Opens a window to give others access to the file, and to take it away again. */
export function ShareButton({ id, title }: { id: string; title: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [shares, setShares] = useState<Share[] | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [pending, startTransition] = useTransition();

  /** Shows the new list, or what went wrong. */
  const run = (action: () => Promise<SharesResult>, done: string, onDone = () => {}) => {
    if (pending) return;
    setMessage("");
    setError("");
    startTransition(async () => {
      const result = await action().catch(() => ({ error: UNREACHABLE }));
      if ("error" in result) {
        setError(result.error);
        return;
      }
      setShares(result.shares);
      setMessage(done);
      onDone();
    });
  };

  const open = () => {
    setShares(null);
    dialog.current?.showModal();
    run(() => loadShares(id), "");
  };

  const add = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const email = String(values.get("email")).trim();
    const request = {
      email,
      role: values.get("role") as Role,
      expires_at: endOfDay(String(values.get("until"))),
    };
    const isKnown = shares?.some((share) => share.email === email.toLowerCase());
    run(
      () => shareFile(id, request),
      `${isKnown ? "Changed for" : "Shared with"} ${email}.`,
      () => {
        // The user may be typing the next one already.
        const field = form.elements.namedItem("email") as HTMLInputElement;
        if (field.value.trim() === email) form.reset();
      },
    );
  };

  return (
    <>
      <button type="button" className="button" onClick={open}>
        Share
      </button>
      <dialog ref={dialog} className="card share" aria-labelledby="share">
        <div className="stack">
          <h2 id="share">Share this file</h2>
          <p className="address">
            People will see it as <strong>{title}</strong>. You can rename it at the end of this
            page.
          </p>
          <form className="stack" onSubmit={add}>
            <div className="field">
              <label htmlFor="share-email">Email address</label>
              <input
                id="share-email"
                name="email"
                type="email"
                maxLength={254}
                autoComplete="off"
                required
              />
            </div>
            <fieldset className="downloads">
              <legend>What they can do</legend>
              <label>
                <input type="radio" name="role" value="viewer" defaultChecked /> Listen and read
              </label>
              <label>
                <input type="radio" name="role" value="editor" /> Also correct the text and download
                it
              </label>
            </fieldset>
            <div className="field">
              <label htmlFor="share-until">Last day (optional)</label>
              <input id="share-until" name="until" type="date" max="9999-12-31" />
            </div>
            <p className="hint">
              We don&apos;t send an email, so please tell them yourself. They need an account with
              this address. If they sign up later, share the file again.
            </p>
            <p className="hint">
              To change someone&apos;s last day, share with the same address again. The new choices
              replace the old ones.
            </p>
            {/* Not disabled: that would lose the keyboard's place on the page. */}
            <button type="submit" className="button" aria-disabled={pending}>
              Share file
            </button>
          </form>
          <p className="notice" role="status">
            {message}
          </p>
          <p className="error" role="alert">
            {error}
          </p>
          {!shares && pending && <p>Loading…</p>}
          <ShareList
            shares={shares}
            isBusy={pending}
            onChange={({ email, expires_at }, role) =>
              run(() => shareFile(id, { email, role, expires_at }), `Changed for ${email}.`)
            }
            onRemove={({ id: shareId, email }) =>
              run(() => stopSharing(id, shareId), `${email} no longer has access.`)
            }
          />
          <div className="dialog-actions">
            <button
              type="button"
              className="button secondary"
              onClick={() => dialog.current?.close()}
            >
              Close
            </button>
          </div>
        </div>
      </dialog>
    </>
  );
}

/** Where the owner is. Null if there is no last day. */
function endOfDay(day: string): string | null {
  return day ? new Date(`${day}T23:59:59`).toISOString() : null;
}
