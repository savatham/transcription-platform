/** Simple line drawings on a grid of 24 by 24. */
const SHAPES = {
  undo: "M9 14 4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3",
  redo: "m15 14 5-5-5-5M20 9H10a6 6 0 0 0 0 12h3",
  speaker: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4 21a8 8 0 0 1 16 0",
  find: "M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13ZM20 20l-4.8-4.8",
  back: "M11 6 5 12l6 6M19 6l-6 6 6 6",
  forward: "m13 6 6 6-6 6M5 6l6 6-6 6",
  play: "M7 4.5v15l12-7.5Z",
  pause: "M8 5v14M16 5v14",
  restore: "M4 4v5h5M4.5 9A8.5 8.5 0 1 1 3.6 14M12 8v4.5l3 2",
  download: "M12 4v11m-5-5 5 5 5-5M4 20h16",
  keyboard: "M3 6h18v12H3ZM7 10h.01M11 10h.01M15 10h.01M8 14h8",
  close: "M6 6l12 12M18 6 6 18",
} as const;

export function Icon({ shape }: { shape: keyof typeof SHAPES }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={SHAPES[shape]} />
    </svg>
  );
}
