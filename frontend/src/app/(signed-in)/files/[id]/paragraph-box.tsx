"use client";

import { createContext, type KeyboardEvent, useContext, useEffect, useRef } from "react";

import { clockTime } from "@/lib/duration";

import type { Segment } from "./save-queue";
import type { Box } from "./use-editing";

type Editing = {
  box: Box | null;
  type: (text: string) => void;
  /** Closed with the keyboard, so the focus has to go back to the text. */
  leave: () => void;
};

/** Lets the box follow the typing without drawing the long text around it again. */
export const EditingContext = createContext<Editing>({
  box: null,
  type: () => {},
  leave: () => {},
});

export const titleOf = ({ start_seconds }: Segment, speaker: string | undefined) =>
  `${speaker || "Paragraph"} at ${clockTime(Math.floor(start_seconds))}`;

export function ParagraphBox({ segment, speaker }: { segment: Segment; speaker: string }) {
  const { box, type, leave } = useContext(EditingContext);
  const area = useRef<HTMLTextAreaElement>(null);
  const caret = useRef(box?.caret ?? 0);
  const text = box?.text ?? "";

  useEffect(() => {
    area.current?.focus({ preventScroll: true });
    area.current?.setSelectionRange(caret.current, caret.current);
    area.current?.scrollIntoView({ block: "nearest" });
  }, []);

  useEffect(() => {
    const fit = () => {
      if (!area.current) return;
      area.current.style.height = "auto";
      const borders = area.current.offsetHeight - area.current.clientHeight;
      area.current.style.height = `${area.current.scrollHeight + borders}px`;
    };
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [text]);

  const onKeyDown = (event: KeyboardEvent) => {
    // Some languages use Enter to choose between suggestions.
    if (event.nativeEvent.isComposing || !["Enter", "Escape"].includes(event.key)) return;
    event.preventDefault();
    leave();
  };

  return (
    <textarea
      ref={area}
      data-box-start={segment.start_seconds}
      aria-label={titleOf(segment, speaker)}
      aria-describedby="edit-keys"
      value={text}
      maxLength={20_000}
      rows={1}
      onChange={(event) => type(event.target.value)}
      onKeyDown={onKeyDown}
    />
  );
}
