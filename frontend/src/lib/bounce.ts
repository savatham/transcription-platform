/** How long before the next word the ball takes off, in seconds of the recording. */
const FLIGHT_SECONDS = 0.25;
// Jumping to a word can end up a hair before it.
const TOLERANCE_SECONDS = 0.01;

/** The last word that has started by then, or -1. `starts` must be in ascending order. */
export function findWord(starts: number[], seconds: number): number {
  let [low, high] = [0, starts.length];
  while (low < high) {
    const middle = (low + high) >> 1;
    if (starts[middle] <= seconds + TOLERANCE_SECONDS) low = middle + 1;
    else high = middle;
  }
  return low - 1;
}

/**
 * How far the ball is on its way to the next word, from 0 to 1. It rests on a word and takes off
 * just in time to land when the next one starts.
 */
export function flightProgress(starts: number[], word: number, seconds: number): number {
  const next = starts[word + 1];
  if (next === undefined) return 0;
  const flight = Math.min(FLIGHT_SECONDS, next - (starts[word] ?? 0));
  if (flight <= 0) return 0;
  return Math.min(1, Math.max(0, 1 - (next - seconds) / flight));
}
