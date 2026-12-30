"use client";

import Link from "next/link";
import { useRef, useState, useTransition } from "react";

import { UNREACHABLE } from "@/lib/api/error";
import { countMinutes } from "@/lib/minutes";

import type { Progress } from "./status";

type Props = {
  title: string;
  progress: Progress;
  /** What it costs, and what the user has. */
  minutes: number;
  balance: number;
  canGetMore: boolean;
  /** Returns the message to show if it fails. */
  action: () => Promise<string | null>;
};

/** Always on the page, but empty while there is nothing to start. */
export function TranscribeButton(props: Props) {
  const { title, progress, minutes, balance, canGetMore, action } = props;
  const place = useRef<HTMLDivElement>(null);
  const [error, setError] = useState("");
  const [pending, startTransition] = useTransition();
  const name = progress === "failed" ? "Try again" : "Transcribe";
  const canStart = progress === "ready" || progress === "failed";
  const isShort = minutes > balance;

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
      {canStart && !isShort && (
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
      {canStart && (
        <p className="hint">
          {isShort ? "Needs" : "Uses"} {countMinutes(minutes)}. You have {balance}.
        </p>
      )}
      {canStart && isShort && (
        <Link href="/minutes">{canGetMore ? "Get more minutes" : "Your minutes"}</Link>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
