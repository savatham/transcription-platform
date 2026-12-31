import type { Editor } from "@tiptap/core";
import { useEditorState } from "@tiptap/react";
import { type MouseEvent, useCallback, useSyncExternalStore } from "react";

import { SKIP_SECONDS } from "./shortcuts";
import { ShortcutsButton } from "./shortcuts-button";
import { Tool } from "./tool";

type Props = {
  editor: Editor;
  canEdit: boolean;
  player: HTMLMediaElement | null;
  onFind: () => void;
};

export function Toolbar({ editor, canEdit, player, onFind }: Props) {
  const { canUndo, canRedo } = useEditorState({
    editor,
    selector: ({ editor }) => ({ canUndo: editor.can().undo(), canRedo: editor.can().redo() }),
  });
  const isPlaying = useIsPlaying(player);
  const chain = () => editor.chain().focus(undefined, { scrollIntoView: false });

  /** The speakers above the paragraphs cannot be reached with Tab: there are too many. */
  const goToSpeaker = () => {
    const { node } = editor.view.domAtPos(editor.state.selection.from);
    const place = node instanceof Element ? node : node.parentElement;
    const paragraph = place?.closest(".turn") ?? editor.view.dom.querySelector(".turn");
    paragraph?.querySelector("select")?.focus();
  };

  return (
    <div className="tools" role="toolbar" aria-label="Tools">
      {canEdit && (
        <>
          <Tool
            name="Undo"
            keys="Ctrl+Z"
            shape="undo"
            aria-disabled={!canUndo}
            onClick={() => chain().undo().run()}
          />
          <Tool
            name="Redo"
            keys="Ctrl+Y"
            shape="redo"
            aria-disabled={!canRedo}
            onClick={() => chain().redo().run()}
          />
          <span className="divider" />
          <Tool name="Change speaker" shape="speaker" text="Speaker" onClick={goToSpeaker} />
        </>
      )}
      <Tool
        name={canEdit ? "Find and replace" : "Find"}
        keys="Ctrl+F"
        shape="find"
        text="Find"
        onClick={onFind}
      />
      <span className="divider" />
      {player && (
        <>
          <Tool
            name={`Back ${SKIP_SECONDS} s`}
            keys="Ctrl+,"
            shape="back"
            onMouseDown={keepFocus}
            onClick={() => skip(player, -SKIP_SECONDS)}
          />
          <Tool
            name={isPlaying ? "Pause" : "Play"}
            keys="Esc"
            shape={isPlaying ? "pause" : "play"}
            onMouseDown={keepFocus}
            onClick={() => playOrPause(player)}
          />
          <Tool
            name={`Forward ${SKIP_SECONDS} s`}
            keys="Ctrl+."
            shape="forward"
            onMouseDown={keepFocus}
            onClick={() => skip(player, SKIP_SECONDS)}
          />
          <span className="divider" />
        </>
      )}
      <ShortcutsButton canEdit={canEdit} />
    </div>
  );
}

function useIsPlaying(player: HTMLMediaElement | null) {
  const subscribe = useCallback(
    (listener: () => void) => {
      const listening = new AbortController();
      for (const event of ["play", "pause", "ended"]) {
        player?.addEventListener(event, listener, { signal: listening.signal });
      }
      return () => listening.abort();
    },
    [player],
  );
  return useSyncExternalStore(subscribe, () => player !== null && !player.paused);
}

/** So that the user can go on typing after a click. */
const keepFocus = (event: MouseEvent) => event.preventDefault();

export function skip(player: HTMLMediaElement | null, seconds: number) {
  if (player) player.currentTime = Math.max(0, player.currentTime + seconds);
}

export function playOrPause(player: HTMLMediaElement | null) {
  if (player?.paused)
    void player.play().catch(() => {}); // the player itself shows what is wrong
  else player?.pause();
}
