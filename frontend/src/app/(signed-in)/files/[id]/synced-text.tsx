import type { Editor } from "@tiptap/core";
import type { Node as Part } from "@tiptap/pm/model";
import { EditorContent } from "@tiptap/react";
import { type MouseEvent, useEffect, useRef, useState } from "react";

import { findWord, flightProgress } from "@/lib/bounce";

import { usePlayback } from "./playback";
import { type SpokenWord, wordsInTime } from "./words";

const BOUNCE_PIXELS = 14;
// Scroll events arrive a little after the scrolling. Until then, they are our own.
const OWN_SCROLL_MS = 100;
const SCROLL_KEYS = ["PageUp", "PageDown", "Home", "End", "ArrowUp", "ArrowDown", " "];

/**
 * The text, with a ball that follows the recording. A long recording has some 18,000 words, so the
 * moving parts change the page directly.
 */
export function SyncedText({ editor }: { editor: Editor }) {
  const { player } = usePlayback();
  const area = useRef<HTMLDivElement>(null);
  const ball = useRef<HTMLDivElement>(null);
  const following = useRef(true);
  const show = useRef(() => {}); // scrolls to the word that is being said
  const [hasLeft, setHasLeft] = useState(false); // the user is somewhere else while it plays

  const setFollowing = (follow: boolean) => {
    following.current = follow;
    setHasLeft(!follow);
  };

  useEffect(() => {
    const [box, dot] = [area.current, ball.current];
    if (!player || !box || !dot) return;
    let read: Part | undefined;
    let words: SpokenWord[] = [];
    let starts: number[] = [];
    let current: SpokenWord | undefined;
    let frame = 0;
    let isRunning = false;
    let glide = 0; // the next frame of our own scrolling
    let ownScrollUntil = 0;

    const rangeOf = (word: SpokenWord) => {
      const range = new Range();
      const { node: first, offset: from } = editor.view.domAtPos(word.from, 1);
      const { node: last, offset: to } = editor.view.domAtPos(word.to, -1);
      range.setStart(first, from);
      range.setEnd(last, to);
      return range;
    };

    const scrollTo = (word: SpokenWord) => {
      cancelAnimationFrame(glide);
      if (isWellInView(rangeOf(word))) return;
      // Not the browser's smooth scrolling: while that runs, Chromium ignores the user's wheel.
      const step = () => {
        if (editor.isDestroyed || word !== current) return;
        // Every time anew: the browser learns the height of paragraphs only when they are shown.
        const left = distanceTo(rangeOf(word));
        if (Math.abs(left) < 1) return;
        const isFar = Math.abs(left) > 2 * window.innerHeight;
        const isCalm = isFar || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        const part = isCalm ? left : Math.sign(left) * Math.max(1, Math.abs(left) * 0.15);
        const before = window.scrollY;
        ownScrollUntil = performance.now() + OWN_SCROLL_MS;
        window.scrollTo({ top: before + part, behavior: "instant" });
        if (window.scrollY !== before) glide = requestAnimationFrame(step);
      };
      step();
    };

    const draw = () => {
      if (editor.isDestroyed) return;
      // It is getting a new link, and goes on at the same place in a moment.
      if (current && player.readyState === HTMLMediaElement.HAVE_NOTHING) return;
      if (read !== editor.state.doc) {
        read = editor.state.doc;
        words = wordsInTime(read);
        starts = words.map(({ start }) => start);
      }
      const seconds = player.currentTime;
      const index = findWord(starts, seconds);
      const [word, next] = [words[index], words[index + 1]];
      const range = word && rangeOf(word);
      if (word !== current) {
        current = word;
        highlight(range);
        if (word && following.current && !player.paused) scrollTo(word);
      }
      moveBall(dot, box, range, next && rangeOf(next), flightProgress(starts, index, seconds));
    };
    const run = () => {
      draw();
      frame = requestAnimationFrame(run);
    };
    const start = () => {
      cancelAnimationFrame(frame);
      // Not when it only goes on with a new link: the user may be reading somewhere else.
      if (!isRunning) {
        setFollowing(true);
        current = undefined; // so that the page scrolls to it
      }
      isRunning = true;
      run();
    };
    const stop = () => {
      isRunning = false;
      cancelAnimationFrame(frame);
      setHasLeft(false);
      draw();
    };
    show.current = () => {
      if (current) scrollTo(current);
    };

    const leave = () => {
      cancelAnimationFrame(glide);
      if (!player.paused && following.current) setFollowing(false);
    };
    const onScroll = () => {
      if (performance.now() > ownScrollUntil) leave();
    };
    // Right after our own scrolling, scroll events alone do not show that the user did it.
    const onKey = ({ target, key }: KeyboardEvent) => {
      const isInText = target === document.body || editor.view.dom.contains(target as Node);
      if (isInText && SCROLL_KEYS.includes(key)) leave();
    };
    const onEdit = ({ transaction }: { transaction: { getMeta: (key: string) => unknown } }) => {
      // Our own changes, such as the times of new words, do not mean that the user is typing.
      if (transaction.getMeta("addToHistory") !== false) leave();
      if (player.paused) draw();
    };
    // Browsers may scroll by themselves when the lines break differently.
    const onResize = () => {
      ownScrollUntil = performance.now() + OWN_SCROLL_MS;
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
    editor.on("update", onEdit);
    if (player.paused) draw();
    else {
      isRunning = true;
      run(); // the original was restored while it plays
    }
    return () => {
      listening.abort();
      editor.off("update", onEdit);
      cancelAnimationFrame(frame);
      cancelAnimationFrame(glide);
      highlight(undefined);
      dot.hidden = true;
    };
  }, [editor, player]);

  /** Listening starts where the user clicks. While it plays, a click only places the cursor. */
  const onClick = (event: MouseEvent) => {
    // The empty part of the page below the text.
    if (event.clientY > editor.view.dom.getBoundingClientRect().bottom) {
      editor.commands.focus("end");
      return;
    }
    const word = event.target instanceof Element && event.target.closest("[data-start]");
    // Selecting text also ends in a click.
    if (!word || !player || !editor.state.selection.empty) return;
    if (player.paused) seek(player, Number(word.getAttribute("data-start")));
    else setFollowing(false);
  };

  const followAgain = () => {
    setFollowing(true);
    show.current();
  };

  return (
    <div ref={area} className="synced">
      <div className="sheet" onClick={onClick}>
        <EditorContent editor={editor} />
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

function seek(player: HTMLMediaElement, seconds: number) {
  player.currentTime = seconds;
}

/** Not with a class: the editor would take that for a change of the text. */
function highlight(word: Range | undefined) {
  if (!("highlights" in CSS)) return; // older browsers show only the ball
  if (word) CSS.highlights.set("spoken", new Highlight(word));
  else CSS.highlights.delete("spoken");
}

/** The first line, if the word is broken into two. */
const boxOf = (word: Range) => word.getClientRects()[0] ?? word.getBoundingClientRect();

/** The part of the window below the player. */
function visiblePart() {
  const player = document.querySelector(".sticky-player");
  const covered = Math.max(0, player?.getBoundingClientRect().bottom ?? 0);
  return { covered, room: window.innerHeight - covered };
}

function isWellInView(word: Range): boolean {
  const { covered, room } = visiblePart();
  const { top, bottom } = boxOf(word);
  return top > covered + 30 && bottom < covered + room * 0.8;
}

/** How far to scroll for a word to be well in view. */
function distanceTo(word: Range): number {
  const { covered, room } = visiblePart();
  return boxOf(word).top - covered - room * 0.25;
}

function moveBall(
  ball: HTMLElement,
  area: HTMLElement,
  word: Range | undefined,
  next: Range | undefined,
  progress: number,
) {
  const from = word ?? next;
  ball.hidden = !from;
  if (!from) return;
  const origin = area.getBoundingClientRect();
  const start = top(from, origin);
  const end = word && next && progress > 0 ? top(next, origin) : start;
  const x = start.x + (end.x - start.x) * progress;
  const y = start.y + (end.y - start.y) * progress;
  const height = 4 * BOUNCE_PIXELS * progress * (1 - progress);
  ball.style.transform = `translate(${x}px, ${y - height}px)`;
}

/** The middle of a word's upper edge, relative to the text. */
function top(word: Range, origin: DOMRect) {
  const { left, width, top } = boxOf(word);
  return { x: left + width / 2 - origin.left, y: top - origin.top };
}
