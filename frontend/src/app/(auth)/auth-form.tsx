"use client";

import { type InputHTMLAttributes, useActionState } from "react";

import type { AuthState } from "./actions";

type FieldName = "email" | "code" | "password" | "new-password";
type Field = {
  name: string;
  label: string;
  hint?: string;
  input: InputHTMLAttributes<HTMLInputElement>;
};

const FIELDS: Record<FieldName, Field> = {
  email: {
    name: "email",
    label: "Email",
    input: { type: "email", autoComplete: "email", maxLength: 254 },
  },
  code: {
    name: "code",
    label: "Code from the email",
    input: { type: "text", autoComplete: "one-time-code", maxLength: 32, spellCheck: false },
  },
  password: {
    name: "password",
    label: "Password",
    input: { type: "password", autoComplete: "current-password", maxLength: 128 },
  },
  "new-password": {
    name: "password",
    label: "Password",
    hint: "At least 12 characters. A few unrelated words work well.",
    input: { type: "password", autoComplete: "new-password", maxLength: 128 },
  },
};

type Props = {
  action: (previous: AuthState, form: FormData) => Promise<AuthState>;
  fields: FieldName[];
  submitLabel: string;
  pendingLabel: string;
};

export function AuthForm({ action, fields, submitLabel, pendingLabel }: Props) {
  const [state, formAction, pending] = useActionState(action, { email: "", error: "" });

  return (
    <form action={formAction} className="stack">
      {fields.map((key) => {
        const { name, label, hint, input } = FIELDS[key];
        return (
          <div className="field" key={key}>
            <label htmlFor={name}>{label}</label>
            <input
              id={name}
              name={name}
              defaultValue={key === "email" ? state.email : undefined}
              aria-describedby={hint ? `${name}-hint` : undefined}
              required
              {...input}
            />
            {hint && (
              <p id={`${name}-hint`} className="hint">
                {hint}
              </p>
            )}
          </div>
        );
      })}
      {/* Always present, so screen readers announce the message when it appears. */}
      <p className="error" aria-live="polite">
        {state.error}
      </p>
      <button type="submit" className="button" disabled={pending}>
        {pending ? pendingLabel : submitLabel}
      </button>
    </form>
  );
}
