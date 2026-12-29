"use client";

import {
  Fragment,
  memo,
  type KeyboardEvent,
  type MouseEvent,
  useEffect,
  useRef,
  useState,
} from "react";

import { findWord, flightProgress } from "@/lib/bounce";
import { clockTime } from "@/lib/duration";

import { ParagraphBox } from "./paragraph-box";
import { usePlayback } from "./playback";
import type { Segment } from "./save-queue";

type Props = {
  segments: Segment[];
  /** By speaker number. Empty if there is nobody to tell apart. */
  labels: ReadonlyMap<number, string>;
  onRename: (speaker: number) => void;
  isEditing: boolean;
  /** The paragraph that is open for typing. */
  openId: string | null;
  /** The paragraph to go back to if what had the focus is gone. */
  returnTo: { id: string } | null;
  onOpen: (segment: Segment, caret: number) => void;
};

const BOUNCE_PIXELS = 14;
// Scroll events arrive a little after the scrolling. Until then, they are our own.
const OWN_SCROLL_MS = 100;
const SCROLL_KEYS = ["PageUp", "PageDown", "Home", "End", "ArrowUp", "ArrowDown", " "];

/**
 * The text, with a ball that follows the recording. A long recording has some 18,000 words, so the
 * moving parts change the page directly instead of having React compare every word again.
 */
export function SyncedText({
  segments,
  labels,
  onRename,
  isEditing,
  openId,
  returnTo,
  onOpen,
}: Props) {
  const { player } = usePlayback();
  const area = useRef<HTMLDivElement>(null);
  const ball = useRef<HTMLDivElement>(null);
  const following = useRef(true);
  const ownScrollUntil = useRef(0);
  const glide = useRef(0); // the next frame of our own scrolling
  const [hasLeft, setHasLeft] = useState(false); // the user scrolled away while it plays

  const setFollowing = (follow: boolean) => {
    following.current = follow;
    setHasLeft(!follow);
  };

  const show = (word: HTMLElement) => {
    cancelAnimationFrame(glide.current);
    const distance = distanceTo(word);
    const goal = window.scrollY + distance;
    const isFar = Math.abs(distance) > 2 * window.innerHeight;
    const calm = isFar || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    // Not the browser's smooth scrolling: while that runs, Chromium ignores the user's wheel.
    const step = () => {
      const before = window.scrollY;
      const left = goal - before;
      if (Math.abs(left) < 1) return;
      const part = calm ? left : Math.sign(left) * Math.max(1, Math.abs(left) * 0.15);
      ownScrollUntil.current = performance.now() + OWN_SCROLL_MS;
      window.scrollTo({ top: before + part, behavior: "instant" });
      if (window.scrollY !== before) glide.current = requestAnimationFrame(step);
    };
    step();
  };

  useEffect(() => {
    const [box, dot] = [area.current, ball.current];
    if (!player || !box || !dot) return;
    const { starts, elements } = wordsInTime(box);
    let current: HTMLElement | undefined;
    let frame = 0;

    const draw = () => {
      const seconds = player.currentTime;
      const index = findWord(starts, seconds);
      const [word, next] = [elements[index], elements[index + 1]];
      if (word !== current) {
        current?.classList.remove("now");
        word?.classList.add("now");
        current = word;
        if (word && following.current && !player.paused) show(word);
      }
      moveBall(dot, box, word, next, flightProgress(starts, index, seconds));
    };
    const run = () => {
      draw();
      frame = requestAnimationFrame(run);
    };
    const start = () => {
      cancelAnimationFrame(frame);
      setFollowing(openId === null); // scrolling away would disturb the typing
      current?.classList.remove("now");
      current = undefined; // so that the page scrolls to it
      run();
    };
    const stop = () => {
      cancelAnimationFrame(frame);
      setHasLeft(false);
      draw();
    };

    const leave = () => {
      cancelAnimationFrame(glide.current);
      if (!player.paused && following.current) setFollowing(false);
    };
    const onScroll = () => {
      if (performance.now() > ownScrollUntil.current) leave();
    };
    // Right after our own scrolling, scroll events alone do not show that the user did it.
    const onKey = (event: globalThis.KeyboardEvent) => {
      const inText = event.target === document.body || wordAt(event.target);
      if (inText && !event.defaultPrevented && SCROLL_KEYS.includes(event.key)) leave();
    };
    // Browsers may scroll by themselves when the lines break differently.
    const onResize = () => {
      ownScrollUntil.current = performance.now() + OWN_SCROLL_MS;
      draw();
    };

    const listening = new AbortController();
    const { signal } = listening;
    player.addEventListener("play", start, { signal });
    player.addEventListener("pause", stop, { signal });
    player.addEventListener("ended", stop, { signal });
    for (const event of ["seeking", "seeked", "loadedmetadata"]) {
      player.addEventListener(event, draw, { signal });
    }
    window.addEventListener("resize", onResize, { signal });
    window.addEventListener("keydown", onKey, { signal });
    window.addEventListener("wheel", leave, { signal, passive: true });
    window.addEventListener("touchmove", leave, { signal, passive: true });
    window.addEventListener("scroll", onScroll, { signal, passive: true });
    if (player.paused) draw();
    else run(); // the page was loaded again, for example after renaming the file
    return () => {
      listening.abort();
      cancelAnimationFrame(frame);
      cancelAnimationFrame(glide.current);
      current?.classList.remove("now");
      dot.hidden = true;
    };
  }, [player, segments, openId]);

  // Only one word can be reached with Tab. The arrow keys pass that on.
  useEffect(() => {
    const box = area.current;
    const first = box?.querySelector<HTMLElement>("[data-start]");
    if (first && !box?.querySelector("[data-start][tabindex]")) makeReachable(box, first);
    const open = openId && document.getElementById(openId);
    const row = open || box?.querySelector("[data-start][tabindex]")?.closest("li");
    if (row) makeSpeakerReachable(box, row);
  }, [segments, isEditing, openId]);

  useEffect(() => {
    if (returnTo === null || document.activeElement !== document.body) return;
    const word = document.getElementById(returnTo.id)?.querySelector<HTMLElement>("[data-start]");
    if (!word) return;
    makeReachable(area.current, word);
    word.focus({ preventScroll: true });
  }, [returnTo]);

  const jump = (word: HTMLElement) => {
    if (!player) return;
    setFollowing(true);
    makeReachable(area.current, word);
    seek(player, Number(word.dataset.start));
  };

  const open = (word: HTMLElement) => {
    const segment = segments.find(({ id }) => id === word.closest("li")?.id);
    if (!segment) return;
    if (player?.paused)
      seek(player, Number(word.dataset.start)); // to listen to this place
    else if (player) setFollowing(false);
    onOpen(segment, caretAt(segment, word));
  };

  const followAgain = () => {
    setFollowing(true);
    const word = area.current?.querySelector<HTMLElement>(".now");
    if (word) show(word);
  };

  const onClick = (event: MouseEvent) => {
    const word = wordAt(event.target);
    // Selecting text to copy it also ends in a click.
    if (word && window.getSelection()?.isCollapsed !== false) (isEditing ? open : jump)(word);
  };

  const onKeyDown = (event: KeyboardEvent) => {
    const word = wordAt(event.target);
    if (!word || event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.key === "Enter" || event.key === " ") {
      (isEditing ? open : jump)(word);
    } else {
      const target = neighbour(area.current, word, event.key);
      if (target === undefined) return;
      if (target) {
        makeReachable(area.current, target);
        target.focus({ preventScroll: true });
        show(target);
        if (player && !player.paused) setFollowing(false); // or it would take them away again
      }
    }
    event.preventDefault();
  };

  return (
    <div ref={area} className="synced">
      <p id="word-keys" className="hint">
        {isEditing
          ? "Select a word to correct its paragraph, or a speaker to name them."
          : "Select a word to jump to it."}{" "}
        With the keyboard, use the arrow keys and Enter.
      </p>
      {isEditing && (
        <p id="edit-keys" className="hint">
          Your corrections are saved by themselves. Enter closes the paragraph.
        </p>
      )}
      {/* The words inside take the keyboard focus, one at a time. */}
      <div onClick={onClick} onKeyDown={onKeyDown}>
        <Words
          segments={segments}
          labels={labels}
          onRename={onRename}
          isEditing={isEditing}
          openId={openId}
        />
      </div>
      <div ref={ball} className="ball" aria-hidden="true" hidden />
      {player && hasLeft && (
        <div className="follow">
          <button type="button" className="button" onClick={followAgain}>
            Follow along
          </button>
        </div>
      )}
    </div>
  );
}

type WordsProps = Pick<Props, "segments" | "labels" | "onRename" | "isEditing" | "openId">;

const Words = memo(function Words({ segments, labels, onRename, isEditing, openId }: WordsProps) {
  return (
    <ol className="transcript">
      {segments.map(
        (segment) =>
          // The user can leave a paragraph out by emptying it.
          (segment.text || isEditing) && (
            <Paragraph
              key={segment.id}
              segment={segment}
              label={labels.get(segment.speaker) ?? ""}
              onRename={isEditing ? onRename : null}
              isOpen={segment.id === openId}
            />
          ),
      )}
    </ol>
  );
});

const Paragraph = memo(function Paragraph({
  segment,
  label,
  onRename,
  isOpen,
}: {
  segment: Segment;
  label: string;
  onRename: Props["onRename"] | null;
  isOpen: boolean;
}) {
  const { start_seconds: start, text } = segment;
  const words = segment.words.length > 0 ? segment.words : [{ start, text: text || "(empty)" }];
  return (
    <li id={segment.id}>
      <p className="speaker">
        {onRename ? (
          // Only one can be reached with Tab: see `makeSpeakerReachable`.
          <button
            type="button"
            className="link"
            tabIndex={-1}
            aria-label={label ? `${label}, change name` : undefined}
            onClick={() => onRename(segment.speaker)}
          >
            {label || "Add speaker"}
          </button>
        ) : (
          label
        )}{" "}
        <span>{clockTime(Math.floor(start))}</span>
      </p>
      {isOpen ? (
        <ParagraphBox segment={segment} speaker={label} />
      ) : (
        <p>
          {words.map((word, index) => (
            <Fragment key={index}>
              <span data-start={word.start}>{word.text}</span>{" "}
            </Fragment>
          ))}
        </p>
      )}
    </li>
  );
});

const allWords = (area: HTMLElement) =>
  Array.from(area.querySelectorAll<HTMLElement>("[data-start]"));

const wordAt = (target: EventTarget | null) =>
  target instanceof Element ? target.closest<HTMLElement>("[data-start]") : null;

/** Sorted, because people who talk at the same time have words that overlap. */
function wordsInTime(area: HTMLElement) {
  // The paragraph that is open for typing counts as one word.
  const found = area.querySelectorAll<HTMLElement>("[data-start], [data-box-start]");
  const words = Array.from(found, (element) => ({
    element,
    start: Number(element.dataset.start ?? element.dataset.boxStart),
  }));
  words.sort((a, b) => a.start - b.start);
  return {
    starts: words.map((word) => word.start),
    elements: words.map((word) => word.element),
  };
}

/** The place of a word in the text of its paragraph. */
function caretAt(segment: Segment, word: HTMLElement) {
  const words = Array.from(word.parentElement?.querySelectorAll("[data-start]") ?? []);
  const before = segment.words.slice(0, words.indexOf(word));
  return before.reduce((length, { text }) => length + text.length + 1, 0);
}

function seek(player: HTMLMediaElement, seconds: number) {
  player.currentTime = seconds;
}

function makeReachable(area: HTMLElement | null, word: HTMLElement) {
  const before = area?.querySelectorAll("[data-start][tabindex]") ?? [];
  for (const name of ["tabindex", "role", "aria-describedby"]) {
    for (const other of before) other.removeAttribute(name);
  }
  word.setAttribute("tabindex", "0");
  word.setAttribute("role", "button");
  word.setAttribute("aria-describedby", "word-keys");
  const row = word.closest("li");
  if (row) makeSpeakerReachable(area, row);
}

/** Of the many speaker buttons, Tab reaches the one of the paragraph that the user is in. */
function makeSpeakerReachable(area: HTMLElement | null, row: HTMLElement) {
  const before = area?.querySelectorAll('.speaker button[tabindex="0"]') ?? [];
  for (const other of before) other.setAttribute("tabindex", "-1");
  row.querySelector(".speaker button")?.setAttribute("tabindex", "0");
}

/** Where an arrow key leads: null at either end, undefined for any other key. */
function neighbour(area: HTMLElement | null, word: HTMLElement, key: string) {
  if (key === "ArrowLeft" || key === "ArrowRight") {
    const words = area ? allWords(area) : [];
    return words[words.indexOf(word) + (key === "ArrowLeft" ? -1 : 1)] ?? null;
  }
  if (key === "ArrowUp" || key === "ArrowDown") {
    const step = key === "ArrowUp" ? "previousElementSibling" : "nextElementSibling";
    let row = word.closest("li")?.[step];
    while (row && !row.querySelector("[data-start]")) row = row[step];
    return row?.querySelector<HTMLElement>("[data-start]") ?? null;
  }
  return undefined;
}

/** How far to scroll for a word to be well in view below the player. 0 if it is already. */
function distanceTo(word: HTMLElement): number {
  const player = document.querySelector(".sticky-player");
  const covered = Math.max(0, player?.getBoundingClientRect().bottom ?? 0);
  const { top, bottom } = word.getBoundingClientRect();
  const room = window.innerHeight - covered;
  if (top > covered + 30 && bottom < covered + room * 0.8) return 0;
  return top - covered - room * 0.25;
}

function moveBall(
  ball: HTMLElement,
  area: HTMLElement,
  word: HTMLElement | undefined,
  next: HTMLElement | undefined,
  progress: number,
) {
  const from = word ?? next;
  ball.hidden = !from || from instanceof HTMLTextAreaElement;
  if (!from || ball.hidden) return;
  const origin = area.getBoundingClientRect();
  const start = top(from, origin);
  const end = word && next && progress > 0 ? top(next, origin) : start;
  const x = start.x + (end.x - start.x) * progress;
  const y = start.y + (end.y - start.y) * progress;
  const height = 4 * BOUNCE_PIXELS * progress * (1 - progress);
  ball.style.transform = `translate(${x}px, ${y - height}px)`;
}

/** The middle of a word's upper edge, relative to the text. */
function top(word: HTMLElement, origin: DOMRect) {
  const { left, width, top } = word.getBoundingClientRect();
  return { x: left + width / 2 - origin.left, y: top - origin.top };
}
