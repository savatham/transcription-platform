import type { Editor } from "@tiptap/core";
import { useSyncExternalStore } from "react";

import { clockTime } from "@/lib/duration";

import { speakersIn } from "./document";
import { RestoreButton } from "./restore-button";
import type { SaveQueue } from "./save-queue";
import { labelsOf } from "./speakers";
import { type Paragraph, textOf } from "./text";

type Props = {
  queue: SaveQueue;
  editor: Editor;
  /** Null if this user may not restore the original. */
  onRestore: (() => Promise<string | null>) | null;
};

/**
 * Draws again only if this part has changed, not for every letter: each time React draws something,
 * it goes through the whole text to find the cursor.
 */
function useQueue<Part>(queue: SaveQueue, select: (state: SaveQueue["state"]) => Part): Part {
  const getPart = () => select(queue.state);
  return useSyncExternalStore(queue.subscribe, getPart, getPart);
}

/** Whether everything is saved, and what to decide or repair if not. */
export function SaveStatus({ queue, editor, onRestore }: Props) {
  const conflict = useQueue(queue, ({ conflicts }) => conflicts.at(0));
  const mine = useQueue(queue, ({ text }) =>
    (text ?? [])
      .filter(({ id }) => conflict?.mine.includes(id))
      .map(textOf)
      .join("\n"),
  );
  const tooLong = useQueue(queue, (state) => state.tooLong);
  const notice = useQueue(queue, (state) => state.notice);
  const problem = useQueue(queue, (state) => state.error);
  const isEdited = useQueue(queue, (state) => state.isEdited);
  const isSaving = useQueue(queue, () => queue.hasUnsaved());

  const titleOf = ({ speaker, words }: Paragraph) => {
    const name = labelsOf({ version: 0, items: speakersIn(editor.state.doc) }).get(speaker);
    const start = words.find((word) => word.start !== null)?.start;
    return `${name || "Paragraph"}${start == null ? "" : ` at ${clockTime(Math.floor(start))}`}`;
  };
  const error =
    problem ||
    (tooLong && `${titleOf(tooLong)}: this paragraph is too long. Press Enter to split it.`) ||
    "";

  return (
    <div className="saving" role="group" aria-label="Editing">
      {conflict && (
        <div className="conflict" role="alert">
          <p>
            <strong>This part was changed in another tab or by someone else.</strong> Which text do
            you want to keep?
          </p>
          <blockquote>{describeText(conflict.mine.length, mine)}</blockquote>
          <button type="button" className="button" onClick={() => queue.resolve("mine")}>
            Keep my text
          </button>
          <blockquote>
            {describeText(conflict.theirs.length, conflict.theirs.map(textOf).join("\n"))}
          </blockquote>
          <button type="button" className="button secondary" onClick={() => queue.resolve("newer")}>
            Keep the other text
          </button>
        </div>
      )}
      <div className="tools">
        {onRestore && <RestoreButton isEdited={isEdited || isSaving} action={onRestore} />}
        <span role="status" className={conflict || error || notice ? "error" : "hint"}>
          {describe(isSaving, conflict !== undefined, error, notice)}
        </span>
      </div>
    </div>
  );
}

const describeText = (paragraphs: number, text: string) =>
  paragraphs === 0 ? "(removed)" : text.trim() || "(empty)";

function describe(isSaving: boolean, hasConflict: boolean, error: string, notice: string) {
  if (hasConflict) return "Not saved";
  if (error) return `Not saved. ${error}`;
  if (isSaving) return "Saving…";
  return notice || "Saved";
}
