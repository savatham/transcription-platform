export const SKIP_SECONDS = 3;

export const SHORTCUTS = [
  ["Esc", "Play or pause"],
  ["Ctrl + ,", `Back ${SKIP_SECONDS} seconds`],
  ["Ctrl + .", `Forward ${SKIP_SECONDS} seconds`],
  ["Ctrl + F", "Find"],
];

export const EDITING_SHORTCUTS = [
  ["Ctrl + H", "Find and replace"],
  ["Ctrl + Z", "Undo"],
  ["Ctrl + Y", "Redo"],
  ["Enter", "Split a paragraph"],
  ["Backspace", "At the start of a paragraph: join it with the one above"],
];
