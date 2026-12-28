"use client";

import { createContext, type ReactNode, useContext, useState } from "react";

type Playback = {
  /** The player on this page. It is replaced when a video falls back to sound. */
  player: HTMLMediaElement | null;
  setPlayer: (player: HTMLMediaElement | null) => void;
};

const PlaybackContext = createContext<Playback>({ player: null, setPlayer: () => {} });

export const usePlayback = () => useContext(PlaybackContext);

/** Lets the text follow the player. */
export function PlaybackProvider({ children }: { children: ReactNode }) {
  const [player, setPlayer] = useState<HTMLMediaElement | null>(null);
  return <PlaybackContext value={{ player, setPlayer }}>{children}</PlaybackContext>;
}
