"use client";

import { useCallback, useState } from "react";

import type { PlayerLinks } from "../actions";

type Props = {
  title: string;
  initialLinks: PlayerLinks;
  getLinks: () => Promise<PlayerLinks | null>;
};

/** Shows the video if this browser can play it, and otherwise plays just the sound. */
export function Player({ title, initialLinks, getLinks }: Props) {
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
      if (player) check(player);
    },
    [check],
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
    onError: (event: React.SyntheticEvent<HTMLMediaElement>) => check(event.currentTarget),
    onLoadedMetadata: (event: React.SyntheticEvent<HTMLMediaElement>) => {
      if (startAt > 0) event.currentTarget.currentTime = startAt;
      check(event.currentTarget);
    },
  };
  if (isVideo) return <video {...shared} src={links.video!} aria-label={`Video: ${title}`} />;
  return (
    <>
      {links.video && (
        <p className="hint">
          This browser can&apos;t show the picture, so you hear only the sound.
        </p>
      )}
      <audio {...shared} src={links.sound} aria-label={`Recording: ${title}`} />
    </>
  );
}
