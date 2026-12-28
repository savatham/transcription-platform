"use client";

import { type ReactNode, type SyntheticEvent, useCallback, useState } from "react";

import type { PlayerLinks } from "../actions";
import { usePlayback } from "./playback";

type Props = {
  title: string;
  initialLinks: PlayerLinks;
  getLinks: () => Promise<PlayerLinks | null>;
  /** Shown next to the speed. */
  children: ReactNode;
};

const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];

/** Shows the video if this browser can play it, and otherwise plays just the sound. */
export function Player({ title, initialLinks, getLinks, children }: Props) {
  const { setPlayer } = usePlayback();
  const [speed, setSpeed] = useState(1);
  // Every load of the page brings new links. Keeping the first ones lets playing go on.
  const [links, setLinks] = useState(initialLinks);
  const [soundOnly, setSoundOnly] = useState(initialLinks.video === null);
  const [startAt, setStartAt] = useState(0);
  const [stopped, setStopped] = useState(false);
  const isVideo = !soundOnly && links.video !== null;

  const check = useCallback((player: HTMLMediaElement) => {
    const { error } = player;
    const isBroken = error !== null && error.code !== MediaError.MEDIA_ERR_NETWORK;
    // A video file without a picture, or with one that this browser cannot decode.
    const hasNoPicture =
      player instanceof HTMLVideoElement &&
      player.readyState >= HTMLMediaElement.HAVE_METADATA &&
      player.videoWidth === 0;
    if (error || hasNoPicture) setStartAt((before) => player.currentTime || before);
    if (player instanceof HTMLVideoElement && (isBroken || hasNoPicture)) setSoundOnly(true);
    else if (error) setStopped(true);
  }, []);

  // The browser may have loaded the player before React was listening to it.
  const checkAtStart = useCallback(
    (player: HTMLMediaElement | null) => {
      setPlayer(player);
      if (player) check(player);
    },
    [check, setPlayer],
  );

  async function tryAgain() {
    const fresh = await getLinks().catch(() => null);
    if (!fresh) return;
    setLinks(fresh);
    setSoundOnly(fresh.video === null);
    setStopped(false);
  }

  if (stopped) {
    return (
      <div role="alert" className="stack">
        <p className="error">The recording stopped loading. Check your connection.</p>
        <div>
          <button type="button" className="button secondary" onClick={tryAgain}>
            Try again
          </button>
        </div>
      </div>
    );
  }

  const shared = {
    ref: checkAtStart,
    className: "player",
    controls: true,
    preload: "metadata",
    onError: (event: SyntheticEvent<HTMLMediaElement>) => check(event.currentTarget),
    // Many browsers have a speed setting in the player too.
    onRateChange: (event: SyntheticEvent<HTMLMediaElement>) =>
      setSpeed(event.currentTarget.playbackRate),
    onLoadedMetadata: (event: SyntheticEvent<HTMLMediaElement>) => {
      event.currentTarget.playbackRate = speed;
      if (startAt > 0) event.currentTarget.currentTime = startAt;
      check(event.currentTarget);
    },
  };
  return (
    <>
      {isVideo ? (
        <video {...shared} src={links.video!} aria-label={`Video: ${title}`} />
      ) : (
        <>
          {links.video && (
            <p className="hint">
              This browser can&apos;t show the picture, so you hear only the sound.
            </p>
          )}
          <audio {...shared} src={links.sound} aria-label={`Recording: ${title}`} />
        </>
      )}
      <div className="player-tools">
        <SpeedChoice speed={speed} />
        {children}
      </div>
    </>
  );
}

function SpeedChoice({ speed }: { speed: number }) {
  const { player } = usePlayback();
  const speeds = SPEEDS.includes(speed) ? SPEEDS : [...SPEEDS, speed].sort((a, b) => a - b);
  return (
    <label>
      Speed{" "}
      <select
        value={speed}
        onChange={(event) => {
          if (player) changeSpeed(player, Number(event.target.value));
        }}
      >
        {speeds.map((choice) => (
          <option key={choice} value={choice}>
            {choice}x
          </option>
        ))}
      </select>
    </label>
  );
}

function changeSpeed(player: HTMLMediaElement, speed: number) {
  player.playbackRate = speed;
}
