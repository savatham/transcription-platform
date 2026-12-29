import type { Node as Part } from "@tiptap/pm/model";

import type { Paragraph, Word } from "./text";

/** A word with its place in the paragraph. */
export type PlacedWord = Word & { from: number; to: number };

/** A word that can be found in the recording, with its place in the whole text. */
export type SpokenWord = { start: number; from: number; to: number };

// Parts of the text never change: an edit replaces them. So only what was edited is read again.
const knownWords = new WeakMap<Part, PlacedWord[]>();
const knownParagraphs = new WeakMap<Part, Paragraph>();

export function wordsOf(paragraph: Part): PlacedWord[] {
  const known = knownWords.get(paragraph);
  if (known) return known;
  const words: PlacedWord[] = [];
  paragraph.forEach((piece, offset) => {
    const time = piece.marks.find(({ type }) => type.name === "word")?.attrs;
    const [start, end]: (number | null)[] = [time?.start ?? null, time?.end ?? null];
    for (const { 0: text, index } of (piece.text ?? "").matchAll(/\S+/g)) {
      const from = offset + index;
      const last = words.at(-1);
      if (last?.to === from) {
        // The same word goes on, for example after a letter that was typed.
        last.text += text;
        last.to = from + text.length;
        last.start = least(Math.min, last.start, start);
        last.end = least(Math.max, last.end, end);
      } else words.push({ text, start, end, from, to: from + text.length });
    }
  });
  knownWords.set(paragraph, words);
  return words;
}

function least(choose: typeof Math.min, one: number | null, other: number | null) {
  return one === null || other === null ? (one ?? other) : choose(one, other);
}

export function readParagraph(paragraph: Part): Paragraph {
  const known = knownParagraphs.get(paragraph);
  if (known) return known;
  const words = wordsOf(paragraph).map(({ text, start, end }) => ({ text, start, end }));
  const { id, speaker } = paragraph.attrs;
  const read = { id, speaker, words };
  knownParagraphs.set(paragraph, read);
  return read;
}

export function readText(doc: Part): Paragraph[] {
  const text: Paragraph[] = [];
  doc.forEach((paragraph) => text.push(readParagraph(paragraph)));
  return text;
}

/** Sorted, because people who talk at the same time have words that overlap. */
export function wordsInTime(doc: Part): SpokenWord[] {
  const words: SpokenWord[] = [];
  doc.forEach((paragraph, offset) => {
    for (const { start, from, to } of wordsOf(paragraph)) {
      if (start !== null) words.push({ start, from: offset + 1 + from, to: offset + 1 + to });
    }
  });
  return words.sort((one, other) => one.start - other.start);
}
