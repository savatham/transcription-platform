import type { components } from "@/lib/api/schema";

/** What the user may do with a file. */
export type Access = components["schemas"]["FileResponse"]["access"];

export type Transcription = components["schemas"]["TranscriptionResponse"];
export type Segment = components["schemas"]["SegmentResponse"];
export type TextChange = components["schemas"]["TextChange"];

/** `start` and `end` are null for a word that was typed and not saved yet. */
export type Word = { text: string; start: number | null; end: number | null };

/** A part of the text by one speaker, as it is in the editor. */
export type Paragraph = { id: string; speaker: number; words: Word[] };

/** A part of the text that was changed here and somewhere else. */
export type Conflict = {
  /** The IDs of my paragraphs. None if I removed them. */
  mine: string[];
  /** Empty if they were removed there. */
  theirs: Segment[];
  /** The IDs of those that both sides have changed. The others only belong to them for now. */
  asked: string[];
  /** The ID of my paragraph before them. */
  before: string | null;
};

/** What the API has, as far as this tab knows. */
export type Known = {
  /** Up to which version of the text this tab knows everything. */
  version: number;
  live: ReadonlyMap<string, Segment>;
  /** Versions of the paragraphs that this tab has removed. */
  removed: ReadonlyMap<string, number>;
};

export const LONGEST_PARAGRAPH = 20_000; // characters, as in the API
// Next.js accepts 1 MB in one request, and a word needs about 50 bytes.
const WORDS_IN_ONE_REQUEST = 5_000;
const PARAGRAPHS_IN_ONE_REQUEST = 2_000;

type Content = Pick<Paragraph, "speaker" | "words">;

export const toParagraph = ({ id, speaker, words }: Segment): Paragraph => ({ id, speaker, words });

export const textOf = ({ words }: Pick<Paragraph, "words">) =>
  words.map(({ text }) => text).join(" ");

export const isTooLong = ({ words }: Paragraph) =>
  words.reduce((length, { text }) => length + text.length + 1, -1) > LONGEST_PARAGRAPH;

/** Whether nothing differs but the times. */
export const isSame = (one: Content, other: Content) =>
  one.words === other.words
    ? one.speaker === other.speaker
    : one.speaker === other.speaker &&
      one.words.length === other.words.length &&
      one.words.every(({ text }, index) => text === other.words[index].text);

const hasSameTimes = (one: Content, other: Content) =>
  one.words === other.words ||
  one.words.every(
    ({ start, end }, index) => start === other.words[index].start && end === other.words[index].end,
  );

export function hasChanges({ live }: Known, text: Paragraph[]): boolean {
  if (live.size !== text.length) return true;
  return text.some((paragraph) => {
    const saved = live.get(paragraph.id);
    return !saved || !isSame(paragraph, saved);
  });
}

/** The API works out when the typed words were said. */
export function withKnownTimes({ live }: Known, text: Paragraph[]): Paragraph[] {
  const isKnown = (paragraph: Paragraph) => {
    const saved = live.get(paragraph.id);
    return !saved || !isSame(paragraph, saved) || hasSameTimes(paragraph, saved);
  };
  if (text.every(isKnown)) return text;
  return text.map((paragraph) =>
    isKnown(paragraph) ? paragraph : { ...paragraph, words: live.get(paragraph.id)!.words },
  );
}

/**
 * What to send next, or null. A very large change takes several requests. Whatever takes words away
 * goes last, so that words that were moved are never missing on both sides.
 */
export function nextChange({ live, removed }: Known, text: Paragraph[]): TextChange | null {
  const changed: TextChange["changed"] = [];
  const shorter: TextChange["changed"] = [];
  let after: string | null = null; // the last one that the API knows by then
  let words = 0;
  const isFull = () => words >= WORDS_IN_ONE_REQUEST || changed.length >= PARAGRAPHS_IN_ONE_REQUEST;

  for (const paragraph of text) {
    const { id, speaker } = paragraph;
    const saved = live.get(id);
    if (isTooLong(paragraph)) {
      if (saved) after = id;
      continue; // has to be made shorter first
    }
    if (!saved || !isSame(paragraph, saved)) {
      const version = saved?.version ?? removed.get(id) ?? null;
      const change = { id, version, after: saved ? null : after, speaker, words: paragraph.words };
      if (saved && paragraph.words.length < saved.words.length) shorter.push(change);
      else if (isFull()) return { changed, removed: [] };
      else {
        changed.push(change);
        words += paragraph.words.length;
      }
    }
    after = id;
  }

  // The missing words may be in the paragraph that cannot be saved.
  const isComplete = !text.some(isTooLong);
  for (const change of isComplete ? shorter : []) {
    if (isFull()) return { changed, removed: [] };
    changed.push(change);
    words += change.words.length;
  }
  const ids = new Set(text.map(({ id }) => id));
  const gone = isComplete ? [...live.values()].filter(({ id }) => !ids.has(id)) : [];
  if (changed.length === 0 && gone.length === 0) return null;
  return { changed, removed: gone.map(({ id, version }) => ({ id, version })) };
}

/** One paragraph in a merge. */
type Entry = {
  mine: Paragraph | null;
  theirs: Segment | null;
  /** Without a question. */
  result: Paragraph | null;
  isTouched: boolean; // by either side
  isConflict: boolean;
};

/** Whether it is what this tab has sent without getting an answer. */
type IsOurs = (id: string, theirs: Segment | null) => boolean;

/**
 * Joins my text with a newer one from somewhere else. Where both changed the same paragraph, mine
 * stays, and the user has to choose. That includes the changes right beside it: they may belong
 * together, as when a paragraph was split or joined.
 */
export function merge(
  known: Known,
  mine: Paragraph[],
  theirs: Segment[],
  open: Conflict[],
  isOurs: IsOurs,
): { text: Paragraph[]; conflicts: Conflict[] } {
  const newer = new Set(theirs.map(({ id }) => id));
  const text: Paragraph[] = [];
  const conflicts: Conflict[] = [];
  // The API may remember it as removed. With a new ID, it can be added again.
  const add = (paragraph: Paragraph) => {
    const isKnown = newer.has(paragraph.id);
    text.push(isKnown ? paragraph : { ...paragraph, id: crypto.randomUUID() });
    return text[text.length - 1].id;
  };
  for (const passage of inPassages(compareAll(known, mine, theirs, open, isOurs))) {
    if (passage.some(({ isConflict }) => isConflict)) {
      const before = text.at(-1)?.id ?? null;
      const mine = passage.flatMap((entry) => (entry.mine ? [add(entry.mine)] : []));
      const theirs = passage.flatMap((entry) => (entry.theirs ? [entry.theirs] : []));
      conflicts.push({ mine, theirs, asked: [...mine, ...theirs.map(({ id }) => id)], before });
    } else for (const { result } of passage) if (result) add(result);
  }
  // Each side has removed what the other one kept.
  return text.length > 0 ? { text, conflicts } : { text: theirs.map(toParagraph), conflicts: [] };
}

/**
 * The open questions for the text as it is now. While they wait, the user can join paragraphs with
 * others or split them, and an answer must be about all of these. It must not be about corrections
 * that the user makes beside them.
 */
export function updateConflicts(known: Known, text: Paragraph[], open: Conflict[]): Conflict[] {
  if (open.length === 0) return open;
  const theirs = [...known.live.values()];
  const ids = new Set([...known.live.keys(), ...text.map(({ id }) => id)]);
  // A paragraph that is only here can be joined with the one before. The question goes with it.
  const moved = open.map((item) => {
    const isGone = item.before !== null && !item.asked.some((id) => ids.has(id));
    return isGone ? { ...item, asked: [item.before!, ...item.asked] } : item;
  });
  const questionOf = new Map(moved.flatMap((item) => item.asked.map((id) => [id, item] as const)));

  const conflicts: Conflict[] = [];
  let group: Entry[] = [];
  let before: string | null = null;
  const close = () => {
    if (group.some(({ isConflict }) => isConflict)) {
      const mine = group.flatMap((entry) => entry.mine ?? []);
      const other = group.flatMap((entry) => entry.theirs ?? []);
      const inGroup = new Set(group.map(idOf));
      const asked = new Set(group.flatMap((entry) => questionOf.get(idOf(entry))?.asked ?? []));
      conflicts.push({
        mine: mine.map(({ id }) => id),
        theirs: other,
        // Those that are gone may come back with undo.
        asked: [...asked].filter((id) => inGroup.has(id) || !ids.has(id)),
        before,
      });
    }
    before = group.findLast(({ mine }) => mine)?.mine?.id ?? before;
    group = [];
  };
  for (const entry of compareAll(known, text, theirs, moved, () => false)) {
    const last = group.at(-1);
    const question = last && questionOf.get(idOf(last));
    const isSameQuestion = question !== undefined && question === questionOf.get(idOf(entry));
    // After splitting or joining, its words are or were in the paragraph before.
    const isPartOfLast = !entry.mine || !entry.theirs;
    const belongs = last?.isTouched && entry.isTouched && (isSameQuestion || isPartOfLast);
    if (!belongs) close();
    group.push(entry);
  }
  close();
  return conflicts;
}

const idOf = ({ mine, theirs }: Entry) => (mine ?? theirs)!.id;

/** All paragraphs of both sides, in the order of the text. */
function compareAll(
  { live }: Known,
  mine: Paragraph[],
  theirs: Segment[],
  open: Conflict[],
  isOurs: IsOurs,
): Entry[] {
  const newer = new Map(theirs.map((segment) => [segment.id, segment]));
  const asked = new Set(open.flatMap(({ asked }) => asked));
  const baseOf = (id: string) => {
    const now = newer.get(id) ?? null;
    return isOurs(id, now) ? now : (live.get(id) ?? null);
  };
  const isEqual = (one: Content | null, other: Content | null) =>
    one && other ? isSame(one, other) : one === other;

  const compare = (id: string, own: Paragraph | null): Entry => {
    const [before, now] = [baseOf(id), newer.get(id) ?? null];
    const isMine = !isEqual(own, before);
    const isTheirs = !isEqual(now, before);
    const isConflict = !isEqual(own, now) && (asked.has(id) || (isMine && isTheirs));
    const result = isMine ? own : now && toParagraph(now);
    return { mine: own, theirs: now, result, isTouched: isMine || isTheirs, isConflict };
  };

  const entries = mine.map((paragraph) => compare(paragraph.id, paragraph));
  const ids = new Set(mine.map(({ id }) => id));
  theirs.forEach((segment, index) => {
    if (ids.has(segment.id)) return;
    const place = placeAfter(
      entries.map((entry) => entry.theirs?.id),
      theirs.slice(0, index).map(({ id }) => id),
    );
    const beside = entries[place];
    // Both sides have split a paragraph at the same place.
    const isTwin = beside?.mine && !beside.theirs && !baseOf(beside.mine.id);
    if (isTwin && !baseOf(segment.id) && isSame(beside.mine!, segment)) {
      entries[place] = { ...beside, theirs: segment, result: toParagraph(segment) };
    } else entries.splice(place, 0, compare(segment.id, null));
  });

  return entries;
}

/** Changes that are next to each other are in one passage. */
function inPassages(entries: Entry[]): Entry[][] {
  const passages: Entry[][] = [];
  for (const entry of entries) {
    const last = passages.at(-1);
    if (entry.isTouched && last?.at(-1)?.isTouched) last.push(entry);
    else passages.push([entry]);
  }
  return passages;
}

/** Takes their version of a passage. `order` is that of the text it is from. */
export function takeTheirs(text: Paragraph[], conflict: Conflict, order: string[]): Paragraph[] {
  const theirs = conflict.theirs.map(toParagraph);
  const replaced = new Set([...conflict.mine, ...theirs.map(({ id }) => id)]);
  const first = text.findIndex(({ id }) => replaced.has(id));
  const left = text.filter(({ id }) => !replaced.has(id));
  const before = order.slice(0, Math.max(0, order.indexOf(theirs[0]?.id)));
  const ids = left.map(({ id }) => id);
  const place = first < 0 ? placeAfter(ids, before) : first;
  return [...left.slice(0, place), ...theirs, ...left.slice(place)];
}

/** Behind the last of these that is there. */
function placeAfter(ids: (string | undefined)[], before: string[]): number {
  const places = new Map(ids.map((id, index) => [id, index]));
  const last = before.findLast((id) => places.has(id));
  return last === undefined ? 0 : places.get(last)! + 1;
}
