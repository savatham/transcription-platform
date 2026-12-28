"use client";

import { useSyncExternalStore } from "react";

const never = () => () => {};

/** Shows a moment in the reader's own time zone, which only the browser knows. */
export function LocalTime({ iso }: { iso: string }) {
  const show = (zone?: string) =>
    new Intl.DateTimeFormat("en", {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone: zone,
    }).format(new Date(iso));
  const text = useSyncExternalStore(
    never,
    () => show(),
    () => `${show("UTC")} UTC`,
  );
  return <time dateTime={iso}>{text}</time>;
}
