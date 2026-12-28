"use client";

import { useActionState } from "react";

import { type AuthState, resendCode } from "./actions";

export function ResendForm() {
  const [state, formAction, pending] = useActionState<AuthState>(resendCode, {
    email: "",
    error: "",
  });

  return (
    <form action={formAction}>
      <p>
        No email? Check your spam folder, or{" "}
        <button type="submit" className="link" disabled={pending}>
          {pending ? "sending…" : "send a new code"}
        </button>
      </p>
      <p className={state.error ? "error" : "hint"} aria-live="polite">
        {state.error || state.notice}
      </p>
    </form>
  );
}
