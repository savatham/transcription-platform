"use client";

import type { Editor } from "@tiptap/core";
import { useEditor, useEditorState } from "@tiptap/react";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";

import { UNREACHABLE } from "@/lib/api/error";

import { loadText, restoreOriginal, saveNames, saveText } from "../actions";
import {
  connect,
  createDocument,
  createExtensions,
  renameSpeaker,
  speakersIn,
  speakersToShow,
} from "./document";
import { DownloadMenu } from "./download-transcript";
import { FindPanel } from "./find-panel";
import { Headers } from "./paragraph-view";
import { usePlayback } from "./playback";
import { queueFor, type SaveQueue } from "./save-queue";
import { SaveStatus } from "./save-status";
import { SKIP_SECONDS } from "./shortcuts";
import { SpeakerDialog } from "./speaker-dialog";
import { SyncedText } from "./synced-text";
import type { Access, Transcription } from "./text";
import { playOrPause, skip, Toolbar } from "./toolbar";

type Props = { id: string; access: Access; transcription: Transcription };

/** The text of a recording: follow it, correct it and download it. */
export function TranscriptEditor({ id, access, transcription }: Props) {
  const [queue] = useState(() =>
    queueFor(
      id,
      {
        saveText: saveText.bind(null, id),
        loadText: loadText.bind(null, id),
        saveNames: saveNames.bind(null, id),
      },
      access !== "viewer",
    ),
  );
  useEffect(() => queue.load(transcription), [queue, transcription]);
  const getRound = () => (queue.state.text ? queue.state.round : null);
  const round = useSyncExternalStore(queue.subscribe, getRound, () => null);

  const isRestored = useRef(false);
  const [message, setMessage] = useState("");

  /** Returns the message to show if it fails. */
  const restore = async () => {
    setMessage("");
    await queue.pause();
    try {
      const result = await restoreOriginal(id);
      if ("error" in result) {
        if (result.error !== UNREACHABLE) return result.error;
        return `${UNREACHABLE} If it was restored after all, the text will change by itself.`;
      }
      isRestored.current = true;
      queue.startAgain(result.original);
      return null;
    } finally {
      if (!isRestored.current) queue.doubt();
      queue.resume();
    }
  };

  /** The button that had the focus was replaced together with the editor. */
  const onReady = useCallback((editor: Editor) => {
    if (!isRestored.current) return;
    isRestored.current = false;
    editor.commands.focus("start", { scrollIntoView: false });
    setMessage("The original is back.");
  }, []);

  return (
    <>
      {round === null ? (
        <p>Preparing the text…</p>
      ) : (
        // A new editor after restoring: what was there before cannot be brought back with undo.
        <TextEditor
          key={round}
          id={id}
          access={access}
          queue={queue}
          onRestore={restore}
          onReady={onReady}
        />
      )}
      <p role="status" className="for-screen-readers">
        {message}
      </p>
    </>
  );
}

type ToolsProps = {
  id: string;
  access: Access;
  queue: SaveQueue;
  onRestore: () => Promise<string | null>;
};
type TextEditorProps = ToolsProps & { onReady: (editor: Editor) => void };

function TextEditor({ id, access, queue, onRestore, onReady }: TextEditorProps) {
  const canEdit = access !== "viewer";
  const [renaming, setRenaming] = useState<number | null>(null); // a speaker
  const [setup] = useState(() => {
    const headers = new Headers(speakersToShow(queue), setRenaming);
    const options = { extensions: createExtensions(headers), content: createDocument(queue) };
    return { headers, options };
  });
  const editor = useEditor({
    ...setup.options,
    immediatelyRender: false, // there is no page to draw on on the server
    shouldRerenderOnTransaction: false,
    editable: canEdit,
    editorProps: {
      attributes: {
        "aria-label": "Transcript",
        "aria-describedby": "keys",
        class: "turns",
        ...(canEdit ? {} : { "aria-readonly": "true", tabindex: "0" }),
      },
    },
  });
  useEffect(() => (editor ? connect(editor, queue) : undefined), [editor, queue]);
  useEffect(() => {
    if (editor) onReady(editor);
  }, [editor, onReady]);

  const closeWindow = () => {
    setRenaming(null);
    setup.headers.returnFocus();
  };

  if (!editor) return <p>Preparing the text…</p>;
  return (
    <>
      <Tools id={id} access={access} editor={editor} queue={queue} onRestore={onRestore} />
      <p id="keys" className="for-screen-readers">
        {canEdit && "Type anywhere. Your changes are saved by themselves. "}
        Esc plays and pauses. More shortcuts are in the tools.
      </p>
      <SyncedText editor={editor} />
      <Renaming editor={editor} queue={queue} number={renaming} onClose={closeWindow} />
    </>
  );
}

/** Stays in view together with the player. */
function Tools({ id, access, editor, queue, onRestore }: ToolsProps & { editor: Editor }) {
  const { player, toolPlace } = usePlayback();
  const [isFinding, setIsFinding] = useState(false);

  const closeFind = () => {
    setIsFinding(false);
    // The panel opens with empty fields next time, so nothing may be left of these.
    editor.commands.setReplaceTerm("");
    editor.commands.setCaseSensitive(false);
    editor.commands.setWholeWord(false);
    editor.chain().clearSearch().focus(undefined, { scrollIntoView: false }).run();
    // The editor does not take the focus by itself if its text cannot be changed.
    if (!editor.isEditable) editor.view.dom.focus({ preventScroll: true });
  };

  const openFind = () => {
    setIsFinding(true);
    document.getElementById("find")?.focus(); // if it was open already
  };

  const onKeyDown = (event: KeyboardEvent) => {
    if (event.isComposing || event.altKey || document.querySelector("dialog[open]")) return;
    const { target } = event;
    const isInTools = target instanceof Element && target.closest(".editor-tools") !== null;
    if (target instanceof HTMLInputElement && !isInTools) return; // the file's name
    const isCommand = event.ctrlKey || event.metaKey;
    const key = event.key.toLowerCase();
    if (key === "escape" && !isCommand) {
      if (isFinding) closeFind();
      else playOrPause(player);
    } else if (isCommand && (key === "f" || key === "h")) openFind();
    else if (isCommand && key === ",") skip(player, -SKIP_SECONDS);
    else if (isCommand && key === ".") skip(player, SKIP_SECONDS);
    else return;
    event.preventDefault();
  };
  const latestOnKeyDown = useRef(onKeyDown);
  useEffect(() => {
    latestOnKeyDown.current = onKeyDown;
  });
  useEffect(() => {
    // Everywhere on the page, because the focus may be nowhere after a click beside the text.
    const listen = (event: KeyboardEvent) => latestOnKeyDown.current(event);
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);

  const canEdit = access !== "viewer";
  const isOwner = access === "owner";
  const tools = (
    <div className="editor-tools">
      <Toolbar editor={editor} canEdit={canEdit} player={player} onFind={openFind} />
      {canEdit && (
        <>
          <SaveStatus queue={queue} editor={editor} onRestore={isOwner ? onRestore : null} />
          <DownloadMenu
            id={id}
            saveFirst={() => queue.flush()}
            hasRecording={isOwner && player !== null}
          />
        </>
      )}
      {isFinding && <FindPanel editor={editor} canReplace={canEdit} onClose={closeFind} />}
    </div>
  );
  return toolPlace ? createPortal(tools, toolPlace) : tools;
}

type RenamingProps = {
  editor: Editor;
  queue: SaveQueue;
  number: number | null;
  onClose: () => void;
};

function Renaming({ editor, queue, number, onClose }: RenamingProps) {
  const items = useEditorState({ editor, selector: ({ editor }) => speakersIn(editor.state.doc) });
  const rename = (number: number, seen: string | null, name: string | null) => {
    if (name === seen) return;
    const current = speakersIn(editor.state.doc).find((speaker) => speaker.number === number);
    if ((current?.name ?? null) === seen) renameSpeaker(editor, number, seen, name);
    // Somebody else has renamed them while the window was open. The queue explains that.
    else queue.rename(number, seen, name);
  };
  return (
    <SpeakerDialog
      number={number}
      speakers={{ version: 0, items }}
      onRename={rename}
      onClose={onClose}
    />
  );
}
