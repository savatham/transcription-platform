import type { components } from "@/lib/api/schema";

export type Speakers = components["schemas"]["SpeakersResponse"];

/** By speaker number. Null takes the name away. */
export type Names = ReadonlyMap<number, string | null>;

export type NamesResult =
  | { speakers: Speakers }
  | { newer: Speakers } // changed in another tab
  | { gone: string } // the transcript was deleted, with the message to show
  | { error: string; temporary: boolean };

export const nameOf = (speakers: Speakers, number: number) =>
  speakers.items.find((speaker) => speaker.number === number)?.name ?? null;

export const newest = (one: Speakers, other: Speakers | null) =>
  other && other.version > one.version ? other : one;

/** Also with those who are not known to the API yet, because they were just added. */
export const withNames = (speakers: Speakers, names: Names): Speakers => {
  const all = new Map([
    ...speakers.items.map(({ number, name }) => [number, name] as const),
    ...names,
  ]);
  const items = [...all].map(([number, name]) => ({ number, name }));
  return { ...speakers, items: items.sort((one, other) => one.number - other.number) };
};

export const automaticName = (number: number) => `Speaker ${number}`;

/** What to write above their paragraphs. Nothing if there is only one, without a name. */
export function labelsOf({ items }: Speakers): ReadonlyMap<number, string> {
  const isAlone = items.length === 1;
  return new Map(
    items.map(({ number, name }) => [number, name ?? (isAlone ? "" : automaticName(number))]),
  );
}

/** Whether both would look the same above a paragraph. */
export const isSameName = (one: string, other: string) => one.toLowerCase() === other.toLowerCase();

/**
 * The new names that cannot be saved, because another tab has renamed the same speaker, or given
 * the name to someone else. `expected` has the names that do not come from another tab.
 */
export function findLost(
  speakers: Speakers,
  names: Names,
  expected: ReadonlyMap<number, ReadonlySet<string | null>>,
): Names {
  const left = new Map(names);
  for (const [number, name] of names) {
    const theirs = nameOf(speakers, number);
    if (theirs !== name && !expected.get(number)?.has(theirs)) left.delete(number);
  }
  // Giving one up brings back the name before it, which can clash with another new one.
  for (let twice = findTwice(speakers, left); twice; twice = findTwice(speakers, left)) {
    left.delete(twice);
  }
  return new Map([...names].filter(([number]) => !left.has(number)));
}

function findTwice(speakers: Speakers, names: Names): number | undefined {
  const all = withNames(speakers, names).items.map(({ number, name }) => ({
    number,
    name: name ?? automaticName(number),
  }));
  return [...names.keys()].find((number) => {
    const name = all.find((speaker) => speaker.number === number)?.name ?? "";
    return all.some((other) => other.number !== number && isSameName(other.name, name));
  });
}

export function describeLost(lost: Names): string {
  const names = [...lost].map(([number, name]) => `“${name ?? automaticName(number)}”`);
  return `Another tab changed the speakers, so this was not saved: ${names.join(", ")}. Please check the names.`;
}
