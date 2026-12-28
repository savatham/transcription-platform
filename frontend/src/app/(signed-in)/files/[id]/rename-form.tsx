"use client";

import { useActionState } from "react";

import { UNREACHABLE } from "@/lib/api/error";

import type { RenameState } from "../actions";

type Props = {
  title: string;
  action: (previous: RenameState, form: FormData) => Promise<RenameState>;
};

export function RenameForm({ title, action }: Props) {
  const [state, formAction, pending] = useActionState(
    (previous: RenameState, form: FormData) =>
      action(previous, form).catch(() => ({
        title: String(form.get("title")),
        error: UNREACHABLE,
        saved: false,
      })),
    { title, error: "", saved: false },
  );

  return (
    <form action={formAction} className="stack">
      <div className="field">
        <label htmlFor="title">Name</label>
        <div className="input-with-button">
          <input id="title" name="title" defaultValue={state.title} maxLength={255} required />
          <button type="submit" className="button secondary" disabled={pending}>
            {pending ? "Saving…" : "Rename"}
          </button>
        </div>
      </div>
      <p className={state.error ? "error" : "notice"} aria-live="polite">
        {state.error || (state.saved ? "The new name was saved." : "")}
      </p>
    </form>
  );
}
