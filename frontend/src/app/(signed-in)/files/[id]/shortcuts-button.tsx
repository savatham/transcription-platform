import { useRef } from "react";

import { EDITING_SHORTCUTS, SHORTCUTS } from "./shortcuts";
import { Tool } from "./tool";

export function ShortcutsButton({ canEdit }: { canEdit: boolean }) {
  const shortcuts = canEdit ? [...SHORTCUTS, ...EDITING_SHORTCUTS] : SHORTCUTS;
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <Tool name="Shortcuts" shape="keyboard" onClick={() => dialog.current?.showModal()} />
      <dialog ref={dialog} className="card" aria-labelledby="shortcuts">
        <div className="stack">
          <h2 id="shortcuts">Shortcuts</h2>
          <dl className="details">
            {shortcuts.map(([keys, meaning]) => (
              <div key={keys} className="shortcut">
                <dt>
                  <kbd>{keys}</kbd>
                </dt>
                <dd>{meaning}</dd>
              </div>
            ))}
          </dl>
          <p className="hint">On a Mac, use Cmd instead of Ctrl.</p>
          <div>
            <button type="button" className="button" onClick={() => dialog.current?.close()}>
              Close
            </button>
          </div>
        </div>
      </dialog>
    </>
  );
}
