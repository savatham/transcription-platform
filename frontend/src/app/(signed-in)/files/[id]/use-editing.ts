import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";

import { saveSegment } from "../actions";
import { queueFor, type Segment } from "./save-queue";

const SAVE_AFTER_MS = 1_000;

/** The paragraph that is open for typing. */
export type Box = {
  id: string;
  version: number;
  text: string;
  /** What has been handed over for saving. */
  committed: string;
  caret: number;
};

type Step = { id: string; before: string; after: string };
type History = { past: Step[]; future: Step[] };

/** A value to draw, which event handlers and timers can also read before the next drawing. */
function useLive<T>(initial: T) {
  const [value, setValue] = useState(initial);
  const live = useRef(initial);
  const set = (next: T) => {
    live.current = next;
    setValue(next);
  };
  return [value, live, set] as const;
}

export function useEditing(fileId: string, loaded: Segment[]) {
  const [queue] = useState(() => queueFor(fileId, saveSegment.bind(null, fileId)));
  const getState = () => queue.state;
  const { saved, drafts, refused, conflict, error } = useSyncExternalStore(
    queue.subscribe,
    getState,
    getState,
  );
  const [box, liveBox, setBox] = useLive<Box | null>(null);
  const [history, liveHistory, setHistory] = useLive<History>({ past: [], future: [] });
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  // Unchanged paragraphs stay the same objects, so that only the others are drawn again.
  const segments = useMemo(
    () =>
      loaded.map((segment) => {
        const latest = saved.has(segment.id) ? queue.latest(segment) : segment;
        const draft = drafts.get(segment.id);
        if (draft === undefined || draft === latest.text) return latest;
        return { ...latest, text: draft, words: [] }; // its words get their times when saved
      }),
    [queue, loaded, saved, drafts],
  );

  const commit = () => {
    clearTimeout(timer.current);
    const open = liveBox.current;
    if (!open) return;
    const after = tidy(open.text);
    if (after === open.committed) return;
    const step = { id: open.id, before: open.committed, after };
    setHistory({ past: [...liveHistory.current.past, step], future: [] });
    setBox({ ...open, committed: after });
    queue.change(open.id, open.version, after);
  };

  const type = (text: string) => {
    if (!liveBox.current) return;
    setBox({ ...liveBox.current, text });
    clearTimeout(timer.current);
    timer.current = setTimeout(commit, SAVE_AFTER_MS);
  };

  const close = () => {
    commit();
    setBox(null);
  };

  const open = (segment: Segment, caret: number) => {
    close();
    const { id, version, text } = segment;
    setBox({ id, version, text, committed: tidy(text), caret });
  };

  /** Returns the paragraph that was changed, if any. */
  const step = (from: "past" | "future"): string | null => {
    commit();
    const [to, was, becomes] =
      from === "past"
        ? (["future", "after", "before"] as const)
        : (["past", "before", "after"] as const);
    const left = [...liveHistory.current[from]];
    for (let last = left.pop(); last; last = left.pop()) {
      const { id } = last;
      const segment = loaded.find((segment) => segment.id === id);
      if (!segment) continue;
      const latest = queue.latest(segment);
      const now = queue.state.drafts.get(id) ?? latest.text;
      // Skips what no longer fits, because another tab has changed that paragraph.
      if (tidy(now) !== last[was]) continue;
      const others = [...liveHistory.current[to], last];
      setHistory(from === "past" ? { past: left, future: others } : { past: others, future: left });
      const text = last[becomes];
      const current = liveBox.current;
      if (current?.id === id) setBox({ ...current, text, committed: text });
      queue.change(id, latest.version, text);
      return id;
    }
    setHistory({ ...liveHistory.current, [from]: [] });
    return null;
  };

  const resolve = (keep: "mine" | "newer") => {
    const open = liveBox.current;
    if (conflict && keep === "newer" && open?.id === conflict.id) {
      clearTimeout(timer.current);
      const { version, text } = conflict;
      setBox({ ...open, version, text, committed: tidy(text) });
    }
    queue.resolve(keep);
  };

  /** Drops everything that is not saved, but only if `action` worked. */
  const replaceAll = async (action: () => Promise<string | null>) => {
    commit();
    await queue.pause();
    try {
      const problem = await action();
      if (problem) return problem;
      clearTimeout(timer.current);
      setBox(null);
      setHistory({ past: [], future: [] });
      queue.discard();
      return null;
    } finally {
      queue.resume();
    }
  };

  const hasUnsavedTyping = box !== null && tidy(box.text) !== box.committed;
  useEffect(() => {
    if (!hasUnsavedTyping) return;
    const warn = (event: Event) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [hasUnsavedTyping]);

  // Moving to another page of the app within that second must not lose the last words.
  const commitOnLeaving = useRef(commit);
  useEffect(() => {
    commitOnLeaving.current = commit;
  });
  useEffect(() => queue.whileTyping(() => commitOnLeaving.current()), [queue]);

  const [refusal] = refused;
  const refusedSegment = refusal && loaded.find((segment) => segment.id === refusal[0]);

  return {
    segments,
    box,
    open,
    type,
    close,
    undo: () => step("past"),
    redo: () => step("future"),
    canUndo: history.past.length > 0 || hasUnsavedTyping,
    canRedo: history.future.length > 0 && !hasUnsavedTyping,
    conflict: conflict && { newer: conflict.text, mine: drafts.get(conflict.id) ?? "" },
    resolve,
    replaceAll,
    error,
    /** A paragraph that the API does not accept. */
    refused: refusedSegment && { segment: refusedSegment, reason: refusal[1] },
    isSaving: drafts.size > 0 || hasUnsavedTyping,
    /** False if something could not be saved. */
    saveNow: () => {
      commit();
      return queue.flush();
    },
  };
}

/** The same as the API does when it stores a text. */
const tidy = (text: string) => text.trim().split(/\s+/).join(" ");
