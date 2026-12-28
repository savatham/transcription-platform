"use client";

import { type FormEvent, useRef } from "react";

import { hasUnsavedText, saveEverything } from "./files/[id]/save-queue";

/** Saves what was just typed first, and asks if that does not work. */
export function SignOutForm({ action }: { action: () => Promise<void> }) {
  const isSure = useRef(false);

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    if (isSure.current || !hasUnsavedText()) return;
    event.preventDefault();
    const form = event.currentTarget;
    void saveEverything().then((isSaved) => {
      const question = "Some corrections are not saved yet. Sign out and lose them?";
      if (!isSaved && !window.confirm(question)) return;
      isSure.current = true;
      form.requestSubmit();
    });
  };

  return (
    <form action={action} onSubmit={onSubmit}>
      <button type="submit" className="button secondary">
        Sign out
      </button>
    </form>
  );
}
