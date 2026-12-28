"use client";

import { createContext, type ReactNode, useContext, useRef, useState } from "react";
import { flushSync } from "react-dom";

const Announce = createContext<(title: string) => void>(() => {});

export const useAnnounceDeletion = () => useContext(Announce);

/** Wraps a list. A deleted row takes the keyboard focus with it, so the focus moves to a message. */
export function DeletionNotice({ children }: { children: ReactNode }) {
  const [title, setTitle] = useState("");
  const message = useRef<HTMLParagraphElement>(null);

  const announce = (deleted: string) => {
    flushSync(() => setTitle(deleted));
    message.current?.focus();
  };

  return (
    <Announce value={announce}>
      {title && (
        <p ref={message} tabIndex={-1} className="notice address">
          {title} was deleted.
        </p>
      )}
      {children}
    </Announce>
  );
}
