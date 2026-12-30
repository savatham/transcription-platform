/** What the text in the editor consists of, and how it stays the same as in the queue. */
import { type Editor, Extension, Mark, Node } from "@tiptap/core";
import { FindAndReplace } from "@tiptap/extension-find-and-replace";
import { Fragment, type Node as Part, Slice } from "@tiptap/pm/model";
import { type EditorState, Plugin } from "@tiptap/pm/state";
import { Step, StepMap, StepResult } from "@tiptap/pm/transform";
import type { EditorView } from "@tiptap/pm/view";
import StarterKit from "@tiptap/starter-kit";

import { drawParagraph, type Headers } from "./paragraph-view";
import type { SaveQueue } from "./save-queue";
import { nameOf, type Speakers, withNames } from "./speakers";
import { isSame, type Paragraph } from "./text";
import { readParagraph, readText, wordsInTime, wordsOf } from "./words";

/** By speaker number. A speaker without a name of their own is missing. */
type SpeakerNames = Record<string, string>;

const FROM_QUEUE = "fromQueue";

const Text = Node.create({
  name: "doc",
  topNode: true,
  content: "block+",
  // Part of the text, so that undo goes back through names and words in the right order.
  addAttributes: () => ({ names: { default: {}, rendered: false } }),
});

const Turn = Node.create<{ headers: Headers }>({
  name: "paragraph",
  group: "block",
  content: "text*",
  addAttributes: () => ({
    id: { default: null, rendered: false, keepOnSplit: false },
    speaker: {
      default: null,
      parseHTML: (element: HTMLElement) => Number(element.dataset.speaker) || null,
      renderHTML: ({ speaker }) => ({ "data-speaker": speaker as number }),
    },
  }),
  parseHTML: () => [{ tag: "p" }],
  renderHTML: ({ HTMLAttributes }) => ["p", HTMLAttributes, 0],
  addNodeView() {
    const { headers } = this.options;
    return ({ editor, node, getPos }) => drawParagraph(editor, node, getPos, headers);
  },
  addKeyboardShortcuts() {
    return { "Shift-Enter": () => this.editor.commands.splitBlock() };
  },
  addProseMirrorPlugins: () => [
    new Plugin({
      appendTransaction: (transactions, _before, state) =>
        transactions.some(({ docChanged }) => docChanged) ? identify(state) : null,
    }),
  ],
});

/** Gives every paragraph an ID of its own and a speaker, after splitting or pasting. */
function identify(state: EditorState) {
  const { tr } = state;
  const seen = new Set<string>();
  let speaker = 1;
  state.doc.forEach(({ attrs }, position) => {
    if (attrs.speaker === null) tr.setNodeAttribute(position, "speaker", speaker);
    else speaker = attrs.speaker;
    if (attrs.id === null || seen.has(attrs.id)) {
      tr.setNodeAttribute(position, "id", crypto.randomUUID());
    } else seen.add(attrs.id);
  });
  return tr.docChanged ? tr : null;
}

const seconds = (name: "start" | "end") => ({
  default: null,
  parseHTML: (element: HTMLElement) => Number(element.dataset[name]),
  renderHTML: (attributes: Record<string, unknown>) => ({ [`data-${name}`]: attributes[name] }),
});

/**
 * Ties a word to its place in the recording. It moves along when the text around it is typed,
 * undone, split or joined, because the editor treats it like bold or italic.
 */
const SpokenWord = Mark.create({
  name: "word",
  keepOnSplit: false,
  addAttributes: () => ({ start: seconds("start"), end: seconds("end") }),
  parseHTML: () => [{ tag: "span[data-start][data-end]" }],
  renderHTML: ({ HTMLAttributes }) => ["span", HTMLAttributes, 0],
  addProseMirrorPlugins() {
    let copied: string | null = null; // from this text
    const remember = (view: EditorView) => {
      copied = textIn(view.state.selection.content());
      return false;
    };
    return [
      new Plugin({
        props: {
          handleDOMEvents: { copy: remember, cut: remember, dragstart: remember },
          transformPasted: (slice, view) => tidyPasted(slice, view, textIn(slice) === copied),
          // A new word next to one from the recording was not said at the same time.
          handleTextInput: (view, from, to, text) => {
            const { tr, schema, doc } = view.state;
            const isAtStart = from === to && doc.resolve(from).parentOffset === 0;
            if (!isAtStart && !/^\s/.test(text)) return false;
            view.dispatch(tr.replaceWith(from, to, schema.text(text)).scrollIntoView());
            return true;
          },
        },
      }),
    ];
  },
});

const textIn = ({ content }: Slice) => content.textBetween(0, content.size, "\n");

/** Words keep their times only when they are moved: in two places, the ball could not follow. */
function tidyPasted(slice: Slice, view: EditorView, isFromHere: boolean): Slice {
  const isDragged = view.dragging?.move === true;
  const used = new Set(isDragged ? [] : wordsInTime(view.state.doc).map(({ start }) => start));
  const tidy = (fragment: Fragment): Fragment => {
    const parts: Part[] = [];
    fragment.forEach((part) => {
      if (part.isText) {
        const start = part.marks[0]?.attrs.start;
        parts.push(isFromHere && !used.has(start) ? part : part.mark([]));
      } else {
        const speaker = isFromHere ? part.attrs.speaker : null;
        parts.push(part.type.create({ id: null, speaker }, tidy(part.content)));
      }
    });
    return Fragment.from(parts);
  };
  return new Slice(tidy(slice.content), slice.openStart, slice.openEnd);
}

/** Gives a speaker another name, unless somebody else has done so in the meantime. */
class SetName extends Step {
  constructor(
    private readonly number: number,
    private readonly expected: string | null,
    private readonly name: string | null,
  ) {
    super();
  }

  apply(doc: Part) {
    const { [this.number]: before = null, ...others } = doc.attrs.names as SpeakerNames;
    if (before !== this.expected) return StepResult.ok(doc);
    const names = this.name === null ? others : { ...others, [this.number]: this.name };
    return StepResult.ok(doc.type.create({ ...doc.attrs, names }, doc.content));
  }

  getMap() {
    return StepMap.empty;
  }

  invert() {
    return new SetName(this.number, this.name, this.expected);
  }

  map() {
    return this;
  }

  toJSON() {
    const { number, expected, name } = this;
    return { stepType: "setName", number, expected, name };
  }
}

const namesIn = (doc: Part) => doc.attrs.names as SpeakerNames;

/** Everybody who speaks in this text or has a name. */
export function speakersIn(doc: Part): Speakers["items"] {
  const names = namesIn(doc);
  const numbers = new Set(Object.keys(names).map(Number));
  doc.forEach(({ attrs }) => numbers.add(attrs.speaker));
  return [...numbers]
    .sort((one, other) => one - other)
    .map((number) => ({ number, name: names[number] ?? null }));
}

export function renameSpeaker(
  { state, view }: Editor,
  number: number,
  before: string | null,
  name: string | null,
) {
  view.dispatch(state.tr.step(new SetName(number, before, name)));
}

/** Draws the speakers above all paragraphs again when they or their names change. */
const SpeakerHeaders = Extension.create<{ headers: Headers }>({
  name: "speakerHeaders",
  onTransaction({ transaction }) {
    if (transaction.docChanged) this.options.headers.show(speakersIn(this.editor.state.doc));
  },
});

export const createExtensions = (headers: Headers) => [
  Text,
  Turn.configure({ headers }),
  SpokenWord,
  SpeakerHeaders.configure({ headers }),
  // Without lists, headings and so on: "1. " at the start of a sentence must stay as it is.
  StarterKit.configure({
    blockquote: false,
    bold: false,
    bulletList: false,
    code: false,
    codeBlock: false,
    document: false,
    gapcursor: false,
    hardBreak: false,
    heading: false,
    horizontalRule: false,
    italic: false,
    link: false,
    listItem: false,
    listKeymap: false,
    orderedList: false,
    paragraph: false,
    strike: false,
    trailingNode: false,
    underline: false,
  }),
  FindAndReplace.configure({ searchDebounceMs: 150 }),
];

const toNode = ({ id, speaker, words }: Paragraph) => ({
  type: "paragraph",
  attrs: { id, speaker },
  content: words.flatMap(({ text, start, end }, index) => [
    ...(index > 0 ? [{ type: "text", text: " " }] : []),
    { type: "text", text, marks: start === null ? [] : [{ type: "word", attrs: { start, end } }] },
  ]),
});

const wantedSpeakers = ({ state }: SaveQueue) =>
  withNames(state.speakers ?? { version: 0, items: [] }, state.names);

export function speakersToShow(queue: SaveQueue): Speakers["items"] {
  const speaking = new Set(queue.state.text?.map(({ speaker }) => speaker));
  const known = wantedSpeakers(queue).items;
  const added = [...speaking].filter((number) => !known.some((item) => item.number === number));
  return [...known, ...added.map((number) => ({ number, name: null }))]
    .filter(({ number, name }) => name !== null || speaking.has(number))
    .sort((one, other) => one.number - other.number);
}

export const createDocument = (queue: SaveQueue) => {
  const named = wantedSpeakers(queue).items.filter(({ name }) => name !== null);
  const names = Object.fromEntries(named.map(({ number, name }) => [number, name]));
  return { type: "doc", attrs: { names }, content: queue.state.text?.map(toNode) };
};

/** Hands every change over for saving, and shows what comes from elsewhere. */
export function connect(editor: Editor, queue: SaveQueue) {
  let shared: Paragraph[] | null = null; // the text that the editor and the queue agree on
  let names = namesIn(editor.state.doc);
  let isWriting = false;

  const show = () => {
    if (isWriting || editor.isDestroyed) return;
    const { text } = queue.state;
    if (text && text !== shared) {
      shared = text;
      showText(editor, text);
    }
    showNames(editor, wantedSpeakers(queue));
    names = namesIn(editor.state.doc);
  };

  const write = ({ transaction }: { transaction: { getMeta: (key: string) => unknown } }) => {
    if (transaction.getMeta(FROM_QUEUE)) return;
    isWriting = true;
    const before = names;
    names = namesIn(editor.state.doc);
    for (const number of new Set([...Object.keys(before), ...Object.keys(names)])) {
      const [was, is] = [before[number] ?? null, names[number] ?? null];
      if (was !== is) queue.rename(Number(number), was, is);
    }
    shared = readText(editor.state.doc);
    queue.write(shared);
    isWriting = false;
    show();
  };

  show();
  editor.on("update", write);
  const unsubscribe = queue.subscribe(show);
  return () => {
    unsubscribe();
    editor.off("update", write);
  };
}

function showNames(editor: Editor, speakers: Speakers) {
  const { tr, doc } = editor.state;
  const names = namesIn(doc);
  const numbers = [
    ...Object.keys(names).map(Number),
    ...speakers.items.map(({ number }) => number),
  ];
  for (const number of new Set(numbers)) {
    const [before, name] = [names[number] ?? null, nameOf(speakers, number)];
    if (before !== name) tr.step(new SetName(number, before, name));
  }
  if (tr.docChanged) editor.view.dispatch(silently(tr));
}

/** Changes only what differs, so that the cursor and undo keep working everywhere else. */
function showText({ state, view }: Editor, text: Paragraph[]) {
  const { tr, schema } = state;
  const left = new Set<string>();
  state.doc.forEach(({ attrs }) => left.add(attrs.id));
  const wanted = new Set(text.map(({ id }) => id));
  let [position, index] = [0, 0];
  for (const paragraph of text) {
    const there = tr.doc.maybeChild(index);
    const isRenumbered = there && !left.has(paragraph.id) && !wanted.has(there.attrs.id);
    if (isRenumbered && isSame(readParagraph(there), paragraph)) {
      // Not replaced, or the cursor would jump out of it.
      left.delete(there.attrs.id);
      left.add(paragraph.id);
      tr.setNodeAttribute(position, "id", paragraph.id);
    }
    if (left.has(paragraph.id)) {
      for (let next = tr.doc.child(index); next.attrs.id !== paragraph.id;) {
        left.delete(next.attrs.id);
        tr.delete(position, position + next.nodeSize);
        next = tr.doc.child(index);
      }
      left.delete(paragraph.id);
      const shown = tr.doc.child(index);
      if (isSame(readParagraph(shown), paragraph)) {
        // Marking words again would disturb writing systems that build a word in several steps.
        if (!view.composing) showTimes(tr, shown, position, paragraph);
      } else {
        // The whole paragraph, so that undo cannot bring back a part of the text before.
        const end = position + shown.nodeSize;
        tr.replaceWith(position, end, schema.nodeFromJSON(toNode(paragraph)));
      }
    } else tr.insert(position, schema.nodeFromJSON(toNode(paragraph)));
    position += tr.doc.child(index).nodeSize;
    index += 1;
  }
  if (index > 0 && position < tr.doc.content.size) tr.delete(position, tr.doc.content.size);
  if (tr.docChanged) view.dispatch(silently(tr));
}

function showTimes(tr: EditorState["tr"], shown: Part, position: number, { words }: Paragraph) {
  const mark = tr.doc.type.schema.marks.word;
  wordsOf(shown).forEach((word, index) => {
    const { start, end } = words[index];
    if (start === null || (word.start === start && word.end === end)) return;
    tr.addMark(position + 1 + word.from, position + 1 + word.to, mark.create({ start, end }));
  });
}

const silently = (tr: EditorState["tr"]) =>
  tr.setMeta(FROM_QUEUE, true).setMeta("addToHistory", false);
