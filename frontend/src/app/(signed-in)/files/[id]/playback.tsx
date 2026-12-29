"use client";

import { createContext, type ReactNode, useContext, useState } from "react";

type Playback = {
  /** The player on this page. It is replaced when a video falls back to sound. */
  player: HTMLMediaElement | null;
  setPlayer: (player: HTMLMediaElement | null) => void;
  /** Below the player, where the tools of the editor stay in view. Null if there is no player. */
  toolPlace: HTMLElement | null;
  setToolPlace: (place: HTMLElement | null) => void;
};

const PlaybackContext = createContext<Playback>({
  player: null,
  setPlayer: () => {},
  toolPlace: null,
  setToolPlace: () => {},
});

export const usePlayback = () => useContext(PlaybackContext);

/** Lets the text follow the player. */
export function PlaybackProvider({ children }: { children: ReactNode }) {
  const [player, setPlayer] = useState<HTMLMediaElement | null>(null);
  const [toolPlace, setToolPlace] = useState<HTMLElement | null>(null);
  return (
    <PlaybackContext value={{ player, setPlayer, toolPlace, setToolPlace }}>
      {children}
    </PlaybackContext>
  );
}

export function ToolPlace() {
  const { setToolPlace } = usePlayback();
  return <div ref={setToolPlace} className="tool-place" />;
}
