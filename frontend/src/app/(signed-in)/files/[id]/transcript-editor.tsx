"use client";

import { useEffect, useRef, useState } from "react";

import { restoreOriginal } from "../actions";
import { DownloadTranscript } from "./download-transcript";
import { EditingContext, titleOf } from "./paragraph-box";
import { RestoreButton } from "./restore-button";
import type { Segment } from "./save-queue";
import { SpeakerDialog } from "./speaker-dialog";
import type { Speakers } from "./speakers";
import { SyncedText } from "./synced-text";
import { useEditing } from "./use-editing";

/** The text of a recording: follow it, correct it and download it. */
export function TranscriptEditor({
  id,
  segments: loaded,
  speakers: loadedSpeakers,
}: {
  id: string;
  segments: Segment[];
  speakers: Speakers;
}) {
  const [isEditing, setIsEditing] = useState(false);
  const [returnTo, setReturnTo] = useState<{ id: string } | null>(null);
  const [renaming, setRenaming] = useState<number | null>(null); // a speaker
  const toggle = useRef<HTMLButtonElement>(null);
  const editing = useEditing(id, loaded, loadedSpeakers);
  const { segments, speakers, labels, box, conflict, refused, notice, isSaving } = editing;
  const error =
    editing.error ||
    (refused &&
      `${titleOf(refused.segment, labels.get(refused.segment.speaker))}: ${refused.reason}`) ||
    "";

  const leave = () => {
    if (box) setReturnTo({ id: box.id });
    editing.close();
  };

  const finish = () => {
    editing.close();
    setIsEditing(false);
    toggle.current?.focus();
  };

  const step = (direction: "undo" | "redo") => {
    const paragraph = document.activeElement?.closest(".transcript li");
    if (paragraph) setReturnTo({ id: paragraph.id }); // the word with the focus may go away
    const changed = editing[direction]();
    if (changed) document.getElementById(changed)?.scrollIntoView({ block: "center" });
  };

  const onKeyDown = (event: KeyboardEvent) => {
    if (event.altKey || !(event.ctrlKey || event.metaKey)) return;
    if (event.target instanceof HTMLInputElement) return; // the file's name has its own undo
    if (document.querySelector("dialog[open]")) return;
    const key = event.key.toLowerCase();
    if (key !== "z" && key !== "y") return;
    event.preventDefault(); // the browser's own undo knows only the open paragraph
    step(key === "y" || event.shiftKey ? "redo" : "undo");
  };

  const latestOnKeyDown = useRef(onKeyDown);
  useEffect(() => {
    latestOnKeyDown.current = onKeyDown;
  });
  useEffect(() => {
    if (!isEditing) return;
    // Everywhere on the page, because the focus may be nowhere after a click beside the text.
    const listen = (event: KeyboardEvent) => latestOnKeyDown.current(event);
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, [isEditing]);

  const restore = () => editing.replaceAll(() => restoreOriginal(id));

  return (
    <div className="stack">
      <DownloadTranscript id={id} saveFirst={editing.saveNow} />
      <div>
        <button
          ref={toggle}
          type="button"
          className="button secondary"
          aria-pressed={isEditing}
          onClick={() => (isEditing ? finish() : setIsEditing(true))}
        >
          Edit
        </button>
      </div>
      <EditingContext value={{ box, type: editing.type, leave }}>
        <SyncedText
          segments={segments}
          labels={labels}
          onRename={setRenaming}
          isEditing={isEditing}
          openId={box?.id ?? null}
          returnTo={returnTo}
          onOpen={(segment, caret) => {
            setReturnTo(null);
            editing.open(segment, caret);
          }}
        />
      </EditingContext>
      <SpeakerDialog
        number={renaming}
        speakers={speakers}
        onRename={editing.rename}
        onClose={() => setRenaming(null)}
      />
      {(isEditing || isSaving || notice) && (
        <div className="edit-bar" role="group" aria-label="Editing">
          {conflict && (
            <div className="conflict" role="alert">
              <p>
                <strong>This paragraph was changed in another tab.</strong> Which text do you want
                to keep?
              </p>
              <blockquote>{conflict.mine || "(empty)"}</blockquote>
              <button type="button" className="button" onClick={() => editing.resolve("mine")}>
                Keep my text
              </button>
              <blockquote>{conflict.newer || "(empty)"}</blockquote>
              <button
                type="button"
                className="button secondary"
                onClick={() => editing.resolve("newer")}
              >
                Keep the other text
              </button>
            </div>
          )}
          <div className="choices">
            {isEditing && (
              <>
                <button
                  type="button"
                  className="button secondary"
                  aria-disabled={!editing.canUndo}
                  onClick={() => step("undo")}
                >
                  Undo
                </button>
                <button
                  type="button"
                  className="button secondary"
                  aria-disabled={!editing.canRedo}
                  onClick={() => step("redo")}
                >
                  Redo
                </button>
                <RestoreButton
                  isEdited={
                    isSaving ||
                    segments.some((segment) => segment.is_edited) ||
                    speakers.items.some((speaker) => speaker.name !== null)
                  }
                  action={restore}
                />
                <button type="button" className="button" onClick={finish}>
                  Done
                </button>
              </>
            )}
            <span role="status" className={conflict || error || notice ? "error" : "hint"}>
              {describe(isSaving, conflict !== null, error, notice)}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}

function describe(isSaving: boolean, hasConflict: boolean, error: string, notice: string) {
  if (hasConflict) return "Not saved";
  if (error) return `Not saved. ${error}`;
  if (isSaving) return "Saving…";
  return notice || "Saved";
}
