import type { Editor } from "@tiptap/core";
import type { Node as Part } from "@tiptap/pm/model";

import { clockTime } from "@/lib/duration";

import { labelsOf, type Speakers } from "./speakers";
import { wordsOf } from "./words";

const NEW = "new";
const RENAME = "rename";

/** The speakers above the paragraphs, which are not part of the text itself. */
export class Headers {
  labels: ReadonlyMap<number, string> = new Map();
  /** To the speaker who was renamed. Browsers do not do that by themselves here. */
  returnFocus = () => {};
  #drawn = new Set<() => void>();

  constructor(
    speakers: Speakers["items"],
    readonly onRename: (speaker: number) => void,
  ) {
    this.labels = labelsOf({ version: 0, items: speakers });
  }

  show(speakers: Speakers["items"]) {
    const before = this.labels;
    this.labels = labelsOf({ version: 0, items: speakers });
    const isSame =
      before.size === this.labels.size &&
      [...this.labels].every(([number, label]) => before.get(number) === label);
    if (!isSame) for (const draw of this.#drawn) draw();
  }

  add(draw: () => void) {
    this.#drawn.add(draw);
    return () => this.#drawn.delete(draw);
  }
}

/** A paragraph with its speaker and time above it. */
export function drawParagraph(
  editor: Editor,
  first: Part,
  position: () => number | undefined,
  headers: Headers,
) {
  let node = first;
  const dom = document.createElement("div");
  dom.className = "turn";
  // The browser skips paragraphs that are not on the screen. It counts a new one as such until it
  // has drawn the page, and would put what is typed before that into the next paragraph.
  dom.style.contentVisibility = "visible";
  requestAnimationFrame(() => dom.style.removeProperty("content-visibility"));
  const header = document.createElement("div");
  header.className = "speaker";
  header.contentEditable = "false";
  const choice = document.createElement("select");
  choice.disabled = !editor.options.editable;
  choice.tabIndex = -1; // or Tab would stop at every paragraph of a long text
  const time = document.createElement("span");
  header.append(choice, time);
  const contentDOM = document.createElement("p");
  dom.append(header, contentDOM);

  const draw = () => {
    const speaker: number = node.attrs.speaker ?? 1;
    // Someone who was just added may not be in the list yet.
    const labels = new Map([[speaker, `Speaker ${speaker}`], ...headers.labels]);
    const own = labels.get(speaker) || "Speaker"; // the only one, without a name
    choice.replaceChildren(
      ...[...labels].map(([number, label]) => new Option(label || own, String(number))),
      new Option("New speaker", NEW),
      new Option(`Rename ${own}…`, RENAME),
    );
    choice.value = String(speaker);
    const start = startOf(node);
    time.textContent = start === undefined ? "" : clockTime(Math.floor(start));
    choice.ariaLabel = time.textContent ? `Speaker at ${time.textContent}` : "Speaker";
  };

  choice.addEventListener("change", () => {
    const { value } = choice;
    choice.value = String(node.attrs.speaker);
    if (value === RENAME) {
      const { id } = node.attrs;
      headers.returnFocus = () => focusSpeaker(editor, id);
      headers.onRename(node.attrs.speaker);
      return;
    }
    const at = position();
    if (at === undefined) return;
    const speaker = value === NEW ? firstFree(headers.labels) : Number(value);
    editor.view.dispatch(editor.state.tr.setNodeAttribute(at, "speaker", speaker));
    editor.commands.focus(undefined, { scrollIntoView: false });
  });
  choice.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      editor.commands.focus();
    } else if ((event.key.startsWith("Arrow") || event.key.length === 1) && canOpen(choice)) {
      // Without opening it, every arrow key would choose, also "New speaker" on the way.
      choice.showPicker();
    } else return;
    event.preventDefault();
    event.stopPropagation();
  });
  const forget = headers.add(draw);
  draw();

  return {
    dom,
    contentDOM,
    update: (next: Part) => {
      if (next.type !== node.type) return false;
      const isMoved = next.attrs.speaker !== node.attrs.speaker || startOf(next) !== startOf(node);
      node = next;
      if (isMoved) draw();
      return true;
    },
    stopEvent: (event: Event) => header.contains(event.target as Node),
    ignoreMutation: (change: { target: Node }) => !contentDOM.contains(change.target),
    destroy: () => void forget(),
  };
}

/** Looks for it, because changing a name draws all paragraphs again. */
function focusSpeaker(editor: Editor, id: string) {
  editor.state.doc.forEach(({ attrs }, position) => {
    if (attrs.id !== id) return;
    const drawn = editor.view.nodeDOM(position);
    if (drawn instanceof HTMLElement) drawn.querySelector("select")?.focus();
  });
}

const canOpen = (choice: HTMLSelectElement) => "showPicker" in choice;

const startOf = (paragraph: Part) =>
  wordsOf(paragraph).find(({ start }) => start !== null)?.start ?? undefined;

/** Not the highest one plus one: numbers end at 1,000, and somebody may have used that. */
function firstFree(speakers: ReadonlyMap<number, unknown>): number {
  let number = 1;
  while (speakers.has(number)) number += 1;
  return number;
}
