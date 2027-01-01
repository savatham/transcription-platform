import { UNREACHABLE } from "@/lib/api/error";
import type { components } from "@/lib/api/schema";

import {
  describeLost,
  findLost,
  type Names,
  type NamesResult,
  newest,
  type Speakers,
} from "./speakers";
import {
  type Conflict,
  hasChanges,
  isSame,
  isTooLong,
  type Known,
  merge,
  nextChange,
  type Paragraph,
  type Segment,
  takeTheirs,
  type TextChange,
  toParagraph,
  type Transcription,
  updateConflicts,
  withKnownTimes,
} from "./text";

type Saved = components["schemas"]["TextChangeResponse"];

export type SaveResult =
  | { saved: Saved }
  | { newer: Transcription } // changed somewhere else
  | { gone: string } // deleted, with the message to show
  | { error: string; temporary: boolean };

type Api = {
  saveText: (change: TextChange) => Promise<SaveResult>;
  /** Null if it cannot be loaded right now. */
  loadText: () => Promise<Transcription | { gone: string } | null>;
  saveNames: (names: Record<string, string | null>, version: number) => Promise<NamesResult>;
};

type State = {
  /** The whole text as it should be. Null until the page has loaded. */
  text: Paragraph[] | null;
  /** Whether some of the text still has to be saved. */
  isUnsaved: boolean;
  /** A paragraph that the API would not accept. */
  tooLong: Paragraph | null;
  /** Paragraphs for which the user has to choose. */
  conflicts: Conflict[];
  /** What the API answered, which can be newer than what the page was loaded with. */
  speakers: Speakers | null;
  /** Names that still have to be saved. */
  names: Names;
  /** Why a new name was dropped. Stays until the next one. */
  notice: string;
  error: string;
  /** Whether there is something to restore. */
  isEdited: boolean;
  /** Counts how often the text was replaced as a whole, so that nothing before it can be undone. */
  round: number;
};

const NOTHING: State = {
  text: null,
  isUnsaved: false,
  tooLong: null,
  conflicts: [],
  speakers: null,
  names: new Map(),
  notice: "",
  error: "",
  isEdited: false,
  round: 0,
};

const SAVE_AFTER_MS = 1_000;
const SAVE_AT_LEAST_EVERY_MS = 5_000; // while the user types on and on
const FIRST_RETRY_MS = 3_000;
const LONGEST_RETRY_MS = 30_000;
const TIMEOUT_MS = 20_000; // a dead connection may never report an error
const REFUSALS_IN_A_ROW = 5;
const FAILURE = { error: UNREACHABLE, temporary: true };

/** Saves the text and the names, and keeps trying while the connection is lost. */
export class SaveQueue {
  state = NOTHING;
  #known: Known = { version: -1, live: new Map(), removed: new Map() };
  #newestSaved = -1; // the version after our last change
  // Sent without an answer so far. The API may have stored it, so it is sent again, unchanged, before
  // anything else: only then is it clear what the next change is based on.
  #sent: { change: TextChange; text: Paragraph[] } | null = null;
  #isBehind = false; // there are changes from somewhere else that this tab has not seen
  #isInDoubt = false; // the API may have restored the original without an answer reaching us
  #refused: Paragraph[] | null = null; // a text that the API does not accept
  #refusals = 0;
  #arrived: Transcription | null = null; // while something was being saved
  // For each new name, what the API may have instead without another tab being involved: the name
  // that the user saw, and those that were sent without getting an answer.
  #expectedNames = new Map<number, Set<string | null>>();
  #lostNames = 0;
  #listeners = new Set<() => void>();
  #running: Promise<void> | null = null;
  #isPaused = false;
  #isClosed = false;

  get isClosed() {
    return this.#isClosed;
  }

  #next: ReturnType<typeof setTimeout> | undefined;
  #saveBy: number | null = null;
  #retryAfter = FIRST_RETRY_MS;

  constructor(private readonly api: Api) {}

  subscribe = (listener: () => void) => {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  };

  hasUnsaved = () =>
    this.state.isUnsaved || this.#sent !== null || this.#isInDoubt || this.state.names.size > 0;

  /** What the page was loaded with, which can also be older than what this tab has saved. */
  load(loaded: Transcription) {
    if (this.#isClosed) return;
    this.#adopt(loaded.speakers);
    if (this.#running) this.#arrived = loaded;
    else this.#take(loaded);
  }

  /** The whole text after every change in the editor. */
  write(text: Paragraph[]) {
    if (this.#isClosed) return;
    this.#setText(text);
    this.#update({ error: "" });
    if (!this.hasUnsaved()) return;
    const now = Date.now();
    this.#saveBy ??= now + SAVE_AT_LEAST_EVERY_MS;
    this.#flushAfter(Math.max(0, Math.min(SAVE_AFTER_MS, this.#saveBy - now)));
  }

  /** `seen` is the name that the user replaces. */
  rename(number: number, seen: string | null, name: string | null) {
    const { names, speakers } = this.state;
    if (this.#isClosed || !speakers) return;
    if (!names.has(number)) this.#expectedNames.set(number, new Set([seen]));
    this.#update({ notice: "", names: new Map(names).set(number, name), isEdited: true });
    this.#adopt(speakers); // another tab may have renamed them while the user was typing
    void this.flush();
  }

  /** Saves now. False if something could not be saved. */
  async flush(): Promise<boolean> {
    clearTimeout(this.#next);
    this.#saveBy = null;
    const lostBefore = this.#lostNames;
    this.#running ??= this.#saveAll().finally(() => {
      this.#running = null;
      this.#takeArrived();
    });
    await this.#running;
    return !this.hasUnsaved() && this.#lostNames === lostBefore;
  }

  /** Answers the first question. */
  resolve(keep: "mine" | "newer") {
    const [conflict, ...others] = this.state.conflicts;
    const { text } = this.state;
    if (!conflict || !text) return;
    this.#update({ conflicts: others });
    if (keep === "newer") {
      this.#setText(takeTheirs(text, conflict, [...this.#known.live.keys()]));
    }
    void this.flush();
  }

  /** Sends nothing more until `resume`, and waits for what is on its way. */
  async pause() {
    this.#isPaused = true;
    clearTimeout(this.#next);
    await this.#running;
  }

  resume() {
    this.#isPaused = false;
    void this.flush();
  }

  /** After restoring has failed: it may have happened all the same. Only while paused. */
  doubt() {
    if (this.#isClosed) return;
    this.#isInDoubt = true;
    this.#update({});
  }

  /** Starts again from this text and forgets what is not saved. Only while paused. */
  startAgain(loaded: Transcription) {
    if (this.#isClosed) return;
    this.#forget();
    this.#update({ ...NOTHING, round: this.state.round + 1, speakers: loaded.speakers });
    this.#take(loaded);
  }

  /** For good, because the user or the file is gone. The text stays on the screen. */
  close() {
    this.#isClosed = true;
    this.#forget();
    const { text, speakers, round } = this.state;
    this.#update({ ...NOTHING, text, speakers, round });
  }

  #forget() {
    clearTimeout(this.#next);
    this.#known = { version: -1, live: new Map(), removed: new Map() };
    this.#newestSaved = -1;
    this.#sent = null;
    this.#isBehind = false;
    this.#isInDoubt = false;
    this.#expectedNames.clear();
    this.#refused = null;
    this.#arrived = null;
  }

  async #saveAll() {
    while (!this.#isPaused && !this.#isClosed) {
      this.#takeArrived();
      // In doubt, the next change could be based on a text that is no longer there.
      if (!this.#isInDoubt) this.#sent ??= this.#nextChange();
      if (this.#sent) {
        if (!(await this.#saveText(this.#sent))) return;
      } else if (this.#isBehind || this.#isInDoubt) {
        if (!(await this.#catchUp())) return;
      } else if (this.state.names.size === 0 || !(await this.#saveNames())) return;
    }
  }

  #nextChange() {
    const { text, conflicts } = this.state;
    // After a conflict, the user has to choose first.
    if (!text || conflicts.length > 0 || text === this.#refused) return null;
    const change = nextChange(this.#known, text);
    return change && { change, text };
  }

  /** False if it has to wait. */
  async #catchUp(): Promise<boolean> {
    this.#isBehind = false; // the next change finds out again if this does not work
    const newer = await inTime(this.api.loadText());
    if (this.#isClosed) return false;
    if (!newer || "error" in newer) {
      if (!this.#isInDoubt) return true;
      this.#retryLater(UNREACHABLE);
      return false;
    }
    if ("gone" in newer) {
      this.close();
      this.#update({ error: newer.gone });
      return false;
    }
    this.#retryAfter = FIRST_RETRY_MS;
    this.#adopt(newer.speakers);
    this.#take(newer);
    this.#isInDoubt = false;
    if (this.state.text !== this.#refused) this.#update({ error: "" });
    return true;
  }

  /** False if it has to wait. */
  async #saveText({ change, text }: { change: TextChange; text: Paragraph[] }): Promise<boolean> {
    const result = await inTime(this.api.saveText(change));
    if (this.#isClosed) return false;
    if ("saved" in result) {
      this.#refusals = 0;
      this.#retryAfter = FIRST_RETRY_MS;
      this.#sent = null;
      this.#remember(change, result.saved);
      this.#update({ error: "", isEdited: true });
    } else if ("gone" in result) {
      this.close();
      this.#update({ error: result.gone });
    } else if ("newer" in result) {
      this.#adopt(result.newer.speakers);
      this.#merge(result.newer);
      this.#sent = null;
      this.#update({ error: "" });
      this.#refusals += 1;
      if (this.#refusals % REFUSALS_IN_A_ROW === 0) {
        this.#retryLater(UNREACHABLE);
        return false;
      }
    } else if (!result.temporary) {
      this.#sent = null;
      this.#refused = text;
      this.#update({ error: result.error });
    } else {
      this.#retryLater(result.error);
      return false;
    }
    return true;
  }

  #remember(change: TextChange, saved: Saved) {
    const live = new Map(this.#known.live);
    const removed = new Map(this.#known.removed);
    const order = [...live.keys()];
    for (const { id, after } of change.changed) {
      if (!live.has(id)) order.splice(after ? order.indexOf(after) + 1 : 0, 0, id);
    }
    saved.changed.forEach((segment, index) => {
      // Our own words, in case the API writes one differently: it would be sent again and again.
      const { words } = change.changed[index];
      const isAligned = words.length === segment.words.length;
      const own = words.map((word, index) => ({
        text: word.text,
        start: isAligned ? segment.words[index].start : (word.start ?? segment.start_seconds),
        end: isAligned ? segment.words[index].end : (word.end ?? segment.end_seconds),
      }));
      live.set(segment.id, { ...segment, words: own });
      removed.delete(segment.id);
    });
    for (const { id } of change.removed) live.delete(id);
    for (const { id, version } of saved.removed) removed.set(id, version);
    this.#newestSaved = saved.text_version;
    // Any other number means that there are changes from somewhere else in between.
    const isNext = saved.text_version === this.#known.version + 1;
    this.#isBehind = saved.text_version > this.#known.version + 1;
    const version = isNext ? saved.text_version : this.#known.version;
    const inOrder = order.flatMap((id) => {
      const segment = live.get(id);
      return segment ? [[id, segment] as const] : [];
    });
    this.#known = { version, live: new Map(inOrder), removed };
    this.#setText(this.state.text ?? []);
  }

  #takeArrived() {
    const arrived = this.#arrived;
    this.#arrived = null;
    if (arrived && !this.#isClosed) this.#take(arrived);
  }

  #take(loaded: Transcription) {
    const { text_version: version } = loaded;
    // A change that was still on its way can have got the same version as the restored text.
    const isNewer = version > this.#known.version || this.#isInDoubt;
    if (!this.state.text) {
      this.#know(loaded);
      this.#setText(loaded.segments.map(toParagraph));
    } else if (isNewer && version >= this.#newestSaved) {
      this.#merge(loaded);
    }
    this.#update({ isEdited: this.state.isEdited || loaded.is_edited });
  }

  #know({ text_version: version, segments }: Transcription) {
    const live = new Map(segments.map((segment) => [segment.id, segment]));
    this.#known = { version, live, removed: new Map() };
  }

  #merge(newer: Transcription) {
    const { changed = [], removed = [] } = this.#sent?.change ?? {};
    const isOurs = (id: string, theirs: Segment | null) => {
      if (!theirs) return removed.some((removal) => removal.id === id);
      const sent = changed.find((change) => change.id === id);
      return sent !== undefined && isSame(sent as Paragraph, theirs);
    };
    const { text, conflicts } = this.state;
    const merged = merge(this.#known, text ?? [], newer.segments, conflicts, isOurs);
    this.#know(newer);
    this.#update({ conflicts: merged.conflicts });
    this.#setText(merged.text);
  }

  #setText(wanted: Paragraph[]) {
    const text = withKnownTimes(this.#known, wanted);
    const isUnsaved = hasChanges(this.#known, text);
    const conflicts = updateConflicts(this.#known, text, this.state.conflicts);
    this.#update({ text, isUnsaved, conflicts, tooLong: text.find(isTooLong) ?? null });
  }

  /** False if it has to wait. */
  async #saveNames(): Promise<boolean> {
    const { names: sent, speakers } = this.state;
    if (!speakers) return false;
    // The API may store them without an answer reaching us.
    for (const [number, name] of sent) this.#expectedNames.get(number)?.add(name);
    const result = await inTime(this.api.saveNames(Object.fromEntries(sent), speakers.version));
    if (this.#isClosed) return false;
    if ("gone" in result) {
      this.close();
      this.#update({ error: result.gone });
    } else if ("error" in result && result.temporary) {
      this.#retryLater(result.error);
      return false;
    } else {
      this.#retryAfter = FIRST_RETRY_MS;
      this.#update({ error: "" });
      if ("newer" in result) {
        this.#adopt(result.newer);
      } else if ("speakers" in result) {
        // In this order, or the names from before would be shown for a moment.
        this.#adopt(result.speakers);
        this.#forgetNames(sent);
        for (const [number, name] of sent) this.#expectedNames.set(number, new Set([name]));
      } else {
        this.#forgetNames(sent);
        this.#lostNames += 1;
        this.#update({ notice: result.error });
      }
    }
    return true;
  }

  /** Goes on from newer names, without replacing what another tab has written meanwhile. */
  #adopt(newer: Speakers) {
    const speakers = newest(newer, this.state.speakers);
    const lost = findLost(speakers, this.state.names, this.#expectedNames);
    this.#update({ speakers });
    if (lost.size === 0) return;
    this.#forgetNames(lost);
    this.#lostNames += lost.size;
    this.#update({ notice: describeLost(lost) });
  }

  /** A name that the user has changed again since then stays. */
  #forgetNames(names: Names) {
    const left = new Map(this.state.names);
    for (const [number, name] of names) {
      if (left.get(number) === name) left.delete(number);
    }
    this.#update({ names: left });
  }

  #retryLater(error: string) {
    this.#update({ error });
    this.#flushAfter(this.#retryAfter);
    this.#retryAfter = Math.min(2 * this.#retryAfter, LONGEST_RETRY_MS);
  }

  #flushAfter(milliseconds: number) {
    clearTimeout(this.#next);
    this.#next = setTimeout(() => void this.flush(), milliseconds);
  }

  #update(change: Partial<State>) {
    this.state = { ...this.state, ...change };
    // Adding the same listener again changes nothing.
    if (this.hasUnsaved()) {
      window.addEventListener("online", this.#onOnline);
      window.addEventListener("beforeunload", this.#warn);
    } else {
      window.removeEventListener("online", this.#onOnline);
      window.removeEventListener("beforeunload", this.#warn);
    }
    for (const listener of this.#listeners) listener();
  }

  #onOnline = () => void this.flush();

  // One for each queue: a shared one would be removed by whoever finishes first.
  #warn = (event: Event) => event.preventDefault();
}

async function inTime<Result>(sending: Promise<Result>): Promise<Result | typeof FAILURE> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const tooLate = new Promise<typeof FAILURE>((resolve) => {
    timer = setTimeout(() => resolve(FAILURE), TIMEOUT_MS);
  });
  const result = await Promise.race([sending.catch(() => FAILURE), tooLate]);
  clearTimeout(timer);
  return result;
}

const queues = new Map<string, SaveQueue>();

/**
 * One for each file for as long as the tab is open. Saving then goes on when the user moves to
 * another page, and coming back never shows an older text.
 */
export function queueFor(fileId: string, api: Api, canEdit: boolean): SaveQueue {
  // On the server, one map would be shared by all users.
  if (typeof window === "undefined") return new SaveQueue(api);
  let queue = queues.get(fileId);
  // Somebody who may only read now must not take their own unsaved text for the real one.
  if (!canEdit && queue?.hasUnsaved()) queue.close();
  // It can be closed although the file is there: access was taken away and given back.
  if (!queue || queue.isClosed) queue = new SaveQueue(api);
  queues.set(fileId, queue);
  return queue;
}

export function hasUnsavedText(): boolean {
  return [...queues.values()].some((queue) => queue.hasUnsaved());
}

/** False if something could not be saved. */
export async function saveEverything(): Promise<boolean> {
  const results = await Promise.all([...queues.values()].map((queue) => queue.flush()));
  return results.every(Boolean);
}

/** After signing out, so that nothing stays behind for the next user of this tab. */
export function forgetEverything() {
  for (const queue of queues.values()) queue.close();
  queues.clear();
}
