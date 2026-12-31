import type { Editor } from "@tiptap/core";
import { useEditorState } from "@tiptap/react";
import type { KeyboardEvent } from "react";

type Props = { editor: Editor; canReplace: boolean; onClose: () => void };

export function FindPanel({ editor, canReplace, onClose }: Props) {
  const { count, current } = useEditorState({
    editor,
    selector: ({ editor }) => {
      const { results, currentIndex } = editor.storage.findAndReplace;
      return { count: results.length, current: currentIndex };
    },
  });

  const go = (direction: "next" | "previous") => {
    if (direction === "next") editor.commands.goToNextResult();
    else editor.commands.goToPreviousResult();
    const { node } = editor.view.domAtPos(editor.state.selection.from);
    const place = node instanceof Element ? node : node.parentElement;
    place?.scrollIntoView({ block: "center" });
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    go(event.shiftKey ? "previous" : "next");
  };

  return (
    <div className="tools find" role="search" aria-label={canReplace ? "Find and replace" : "Find"}>
      <input
        id="find"
        aria-label="Find"
        placeholder="Find"
        autoFocus
        onChange={(event) => editor.commands.setSearchTerm(event.target.value)}
        onKeyDown={onKeyDown}
      />
      {canReplace && (
        <input
          aria-label="Replace with"
          placeholder="Replace with"
          onChange={(event) => editor.commands.setReplaceTerm(event.target.value)}
        />
      )}
      <label>
        <input
          type="checkbox"
          onChange={(event) => editor.commands.setCaseSensitive(event.target.checked)}
        />{" "}
        Match capitals
      </label>
      <label>
        <input
          type="checkbox"
          onChange={(event) => editor.commands.setWholeWord(event.target.checked)}
        />{" "}
        Whole words
      </label>
      <span role="status">{count === 0 ? "No results" : `${(current ?? 0) + 1} of ${count}`}</span>
      <button type="button" className="tool" onClick={() => go("previous")}>
        Previous
      </button>
      <button type="button" className="tool" onClick={() => go("next")}>
        Next
      </button>
      {canReplace && (
        <>
          {" "}
          <button type="button" className="tool" onClick={() => editor.commands.replace()}>
            Replace
          </button>
          <button type="button" className="tool" onClick={() => editor.commands.replaceAll()}>
            Replace all
          </button>
        </>
      )}
      <button type="button" className="tool" onClick={onClose}>
        Close
      </button>
    </div>
  );
}
