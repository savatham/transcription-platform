"use client";

import { type ReactNode, type SyntheticEvent, useCallback, useRef, useState } from "react";

import type { PlayerLinks } from "../actions";
import { usePlayback } from "./playback";

type Props = {
  title: string;
  initialLinks: PlayerLinks;
  getLinks: () => Promise<PlayerLinks | { gone: string } | null>;
  /** Shown next to the speed. */
  children: ReactNode;
};

const STOPPED = "The recording stopped loading. Check your connection.";
// Links work for 10 minutes. An error soon after getting a new one has another reason.
const RENEW_AT_MOST_EVERY_MS = 60_000;
const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];

/** Shows the video if this browser can play it, and otherwise plays just the sound. */
export function Player({ title, initialLinks, getLinks, children }: Props) {
  const { setPlayer } = usePlayback();
  const [speed, setSpeed] = useState(1);
  // Every load of the page brings new links. Keeping the old ones lets playing go on.
  const [links, setLinks] = useState(initialLinks);
  const [soundOnly, setSoundOnly] = useState(initialLinks.video === null);
  const [problem, setProblem] = useState("");
  const [loadLinks] = useState(() => getLinks); // stays the same when the page loads again
  const renewedAt = useRef(-Infinity);
  const isRenewing = useRef(false);
  const hadPicture = useRef(false);
  // What to go back to, from when loading fails until it works again.
  const before = useRef<{ seconds: number; isPlaying: boolean } | null>(null);
  const isVideo = !soundOnly && links.video !== null;

  const remember = (player: HTMLMediaElement) => {
    // A player that has not loaded anything knows nothing new.
    if (before.current && player.readyState === HTMLMediaElement.HAVE_NOTHING) return;
    before.current = { seconds: player.currentTime, isPlaying: !player.paused };
  };

  /** False if the player would only try the same again. */
  const renew = useCallback(
    async (player: HTMLMediaElement | null) => {
      const fresh = await loadLinks().catch(() => null);
      if (!fresh || "gone" in fresh) {
        setProblem(fresh?.gone ?? STOPPED);
        return true;
      }
      const old = player?.getAttribute("src");
      if (old === fresh.sound || old === fresh.video) return false; // made in the same second
      if (!player) setSoundOnly(fresh.video === null);
      // The user may have moved or started it meanwhile. That it is paused says nothing: Chrome
      // pauses a player that cannot go on.
      else if (before.current && player.readyState > HTMLMediaElement.HAVE_NOTHING) {
        before.current.seconds = player.currentTime;
        before.current.isPlaying ||= !player.paused;
      }
      setLinks(fresh);
      setProblem("");
      return true;
    },
    [loadLinks],
  );

  const check = useCallback(
    async (player: HTMLMediaElement) => {
      const { error } = player;
      if (error && isRenewing.current) return;
      const isBroken = error !== null && error.code !== MediaError.MEDIA_ERR_NETWORK;
      // A video file without a picture, or with one that this browser cannot decode.
      const hasNoPicture =
        player instanceof HTMLVideoElement &&
        player.readyState >= HTMLMediaElement.HAVE_METADATA &&
        player.videoWidth === 0;
      if (player instanceof HTMLVideoElement && player.videoWidth > 0) hadPicture.current = true;
      if (error || hasNoPicture) remember(player);
      // Any error can mean that the link has expired: browsers do not say.
      if (error && performance.now() - renewedAt.current > RENEW_AT_MOST_EVERY_MS) {
        renewedAt.current = performance.now();
        isRenewing.current = true;
        const isRenewed = await renew(player);
        isRenewing.current = false;
        if (isRenewed) return;
      }
      // Without a picture so far, or with a new link, it is not the connection.
      const isUndecodable = error?.code === MediaError.MEDIA_ERR_DECODE;
      const isUnplayable = hasNoPicture || isUndecodable || (isBroken && !hadPicture.current);
      if (player instanceof HTMLVideoElement && isUnplayable) setSoundOnly(true);
      else if (error) setProblem(STOPPED);
    },
    [renew],
  );

  // The browser may have loaded the player before React was listening to it.
  const checkAtStart = useCallback(
    (player: HTMLMediaElement | null) => {
      setPlayer(player);
      if (player) void check(player);
    },
    [check, setPlayer],
  );

  async function tryAgain() {
    if (isRenewing.current) return; // a second click would load it from the start
    isRenewing.current = true;
    await renew(null);
    isRenewing.current = false;
  }

  if (problem) {
    return (
      <div role="alert" className="stack">
        <p className="error">{problem}</p>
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
    onError: (event: SyntheticEvent<HTMLMediaElement>) => void check(event.currentTarget),
    // Many browsers have a speed setting in the player too.
    onRateChange: ({ currentTarget: player }: SyntheticEvent<HTMLMediaElement>) => {
      setSpeed(player.playbackRate);
      player.defaultPlaybackRate = player.playbackRate; // what it goes back to with a new link
    },
    onLoadedMetadata: ({ currentTarget: player }: SyntheticEvent<HTMLMediaElement>) => {
      player.playbackRate = speed;
      if (before.current) {
        player.currentTime = before.current.seconds;
        if (before.current.isPlaying) void player.play().catch(() => {}); // it may not be allowed
        before.current = null;
      }
      void check(player);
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
