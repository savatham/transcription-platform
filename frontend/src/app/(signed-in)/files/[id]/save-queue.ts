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

export type Segment = components["schemas"]["SegmentResponse"];

export type SaveResult =
  | { segment: Segment }
  | { newer: Segment } // changed in another tab
  | { gone: string } // deleted, with the message to show
  | { error: string; temporary: boolean };

type Api = {
  saveText: (segmentId: string, text: string, version: number) => Promise<SaveResult>;
  saveNames: (names: Record<string, string | null>, version: number) => Promise<NamesResult>;
};

type State = {
  /** What the API answered, which can be newer than what the page was loaded with. */
  saved: ReadonlyMap<string, Segment>;
  /** Texts that still have to be saved. */
  drafts: ReadonlyMap<string, string>;
  /** Drafts that the API does not accept, with the reason. They wait for the next change. */
  refused: ReadonlyMap<string, string>;
  conflict: Segment | null;
  /** What the API answered, which can be newer than what the page was loaded with. */
  speakers: Speakers | null;
  /** Names that still have to be saved. */
  names: Names;
  /** Why a new name was dropped. Stays until the next one. */
  notice: string;
  error: string;
};

const NOTHING: State = {
  saved: new Map(),
  drafts: new Map(),
  refused: new Map(),
  conflict: null,
  speakers: null,
  names: new Map(),
  notice: "",
  error: "",
};

const FIRST_RETRY_MS = 3_000;
const LONGEST_RETRY_MS = 30_000;
const TIMEOUT_MS = 20_000; // a dead connection may never report an error
const FAILURE = { error: UNREACHABLE, temporary: true };

/** Saves names and one paragraph after the other, and keeps trying while the connection is lost. */
export class SaveQueue {
  state = NOTHING;
  #versions = new Map<string, number>(); // the version that each draft is based on
  // Texts that were sent without getting an answer. The API may have stored them all the same.
  #unanswered = new Map<string, Set<string>>();
  // For each new name, what the API may have instead without another tab being involved: the name
  // that the user saw, and those that were sent without getting an answer.
  #expectedNames = new Map<number, Set<string | null>>();
  #lostNames = 0;
  #commitTyping: (() => void) | null = null;
  #listeners = new Set<() => void>();
  #running: Promise<void> | null = null;
  #isPaused = false;
  #isClosed = false;
  #retry: ReturnType<typeof setTimeout> | undefined;
  #retryAfter = FIRST_RETRY_MS;

  constructor(private readonly api: Api) {}

  subscribe = (listener: () => void) => {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  };

  /** `commit` hands over what was typed in the last moment, while the editor is on the screen. */
  whileTyping(commit: () => void) {
    this.#commitTyping = commit;
    return () => {
      commit();
      this.#commitTyping = null;
    };
  }

  hasUnsavedText() {
    this.#commitTyping?.();
    return this.#hasDrafts();
  }

  #hasDrafts() {
    return this.state.drafts.size > 0 || this.state.names.size > 0;
  }

  /** The newest version of a paragraph that this tab knows. */
  latest(loaded: Segment): Segment {
    const saved = this.state.saved.get(loaded.id);
    return saved && saved.version > loaded.version ? saved : loaded;
  }

  /** `version` is the one that the user was looking at. */
  change(id: string, version: number, text: string) {
    if (this.#isClosed) return;
    if (!this.state.drafts.has(id)) {
      this.#versions.set(id, Math.max(version, this.state.saved.get(id)?.version ?? 0));
    }
    const drafts = new Map(this.state.drafts).set(id, text);
    this.#update({ drafts, refused: without(this.state.refused, id) });
    void this.flush();
  }

  /** `loaded` is what the page was loaded with, and `seen` the name that the user replaces. */
  rename(loaded: Speakers, number: number, seen: string | null, name: string | null) {
    if (this.#isClosed) return;
    this.#update({ notice: "" });
    this.#adopt(loaded);
    const { names } = this.state;
    if (!names.has(number)) this.#expectedNames.set(number, new Set([seen]));
    this.#update({ names: new Map(names).set(number, name) });
    this.#adopt(loaded); // another tab may have renamed them while the user was typing
    void this.flush();
  }

  /** Saves now. False if something could not be saved. */
  async flush(): Promise<boolean> {
    clearTimeout(this.#retry);
    const lostBefore = this.#lostNames;
    this.#running ??= this.#saveAll().finally(() => (this.#running = null));
    await this.#running;
    return !this.#hasDrafts() && this.#lostNames === lostBefore;
  }

  resolve(keep: "mine" | "newer") {
    const newer = this.state.conflict;
    if (!newer) return;
    this.#versions.set(newer.id, newer.version);
    if (keep === "newer") this.#keepSaved(newer, this.state.drafts.get(newer.id));
    this.#update({ conflict: null });
    void this.flush();
  }

  /** Sends nothing more until `resume`, and waits for what is on its way. */
  async pause() {
    this.#isPaused = true;
    clearTimeout(this.#retry);
    await this.#running;
  }

  resume() {
    this.#isPaused = false;
    void this.flush();
  }

  /** Forgets what is not saved. */
  discard() {
    clearTimeout(this.#retry);
    this.#unanswered.clear();
    this.#expectedNames.clear();
    const { saved, speakers } = this.state;
    this.#update({ ...NOTHING, saved, speakers });
  }

  /** For good, because the user or the file is gone. */
  close() {
    this.#isClosed = true;
    this.discard();
  }

  async #saveAll() {
    while (!this.#isPaused && !this.#isClosed) {
      // After a conflict, the user has to choose first.
      const draft =
        !this.state.conflict && [...this.state.drafts].find(([id]) => !this.state.refused.has(id));
      if (!draft) {
        if (this.state.names.size === 0 || !(await this.#saveNames())) return;
        continue;
      }
      const [id, text] = draft;
      const result = await inTime(this.api.saveText(id, text, this.#versions.get(id) ?? 0));
      if ("segment" in result) {
        this.#versions.set(id, result.segment.version);
        this.#keepSaved(result.segment, text);
        this.#retryAfter = FIRST_RETRY_MS;
      } else if (!this.state.drafts.has(id)) {
        continue; // discarded meanwhile
      } else if ("newer" in result) {
        if (this.#unanswered.get(id)?.has(result.newer.text)) {
          // Not another tab: this is our own text, whose answer got lost.
          this.#versions.set(id, result.newer.version);
          this.#keepSaved(result.newer, result.newer.text);
        } else {
          this.#update({ conflict: result.newer });
        }
      } else if ("gone" in result) {
        this.close();
        this.#update({ error: result.gone });
      } else if (!result.temporary) {
        this.#update({ refused: new Map(this.state.refused).set(id, result.error) });
      } else {
        this.#unanswered.set(id, new Set(this.#unanswered.get(id)).add(text));
        this.#retryLater(result.error);
        return;
      }
    }
  }

  /** False if it has to wait. */
  async #saveNames(): Promise<boolean> {
    const { names: sent, speakers } = this.state;
    if (!speakers) return false;
    // The API may store them without an answer reaching us.
    for (const [number, name] of sent) this.#expectedNames.get(number)?.add(name);
    const result = await inTime(this.api.saveNames(Object.fromEntries(sent), speakers.version));
    if ("gone" in result) {
      this.close();
      this.#update({ error: result.gone });
    } else if ("error" in result && result.temporary) {
      if (this.state.names.size === 0) return true; // discarded meanwhile
      this.#retryLater(result.error);
      return false;
    } else {
      this.#retryAfter = FIRST_RETRY_MS;
      this.#update({ error: "" });
      if ("newer" in result) {
        this.#adopt(result.newer);
      } else if ("speakers" in result) {
        this.#forgetNames(sent);
        for (const [number, name] of sent) this.#expectedNames.set(number, new Set([name]));
        this.#adopt(result.speakers);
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
    this.#retry = setTimeout(() => void this.flush(), this.#retryAfter);
    this.#retryAfter = Math.min(2 * this.#retryAfter, LONGEST_RETRY_MS);
  }

  /** The user may have typed on since `text` was sent. That stays a draft. */
  #keepSaved(segment: Segment, text: string | undefined) {
    this.#unanswered.delete(segment.id);
    const { drafts, saved } = this.state;
    this.#update({
      saved: new Map(saved).set(segment.id, segment),
      drafts: drafts.get(segment.id) === text ? without(drafts, segment.id) : drafts,
      error: "",
    });
  }

  #update(change: Partial<State>) {
    this.state = { ...this.state, ...change };
    // Adding the same listener again changes nothing.
    if (this.#hasDrafts()) {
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

function without<Value>(map: ReadonlyMap<string, Value>, id: string) {
  const others = new Map(map);
  others.delete(id);
  return others;
}

const queues = new Map<string, SaveQueue>();

/**
 * One for each file for as long as the tab is open. Saving then goes on when the user moves to
 * another page, and coming back never shows an older text.
 */
export function queueFor(fileId: string, api: Api): SaveQueue {
  // On the server, one map would be shared by all users.
  if (typeof window === "undefined") return new SaveQueue(api);
  const queue = queues.get(fileId) ?? new SaveQueue(api);
  queues.set(fileId, queue);
  return queue;
}

export function hasUnsavedText(): boolean {
  return [...queues.values()].some((queue) => queue.hasUnsavedText());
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
