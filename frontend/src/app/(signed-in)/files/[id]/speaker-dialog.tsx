"use client";

import { type SubmitEvent, useEffect, useRef, useState } from "react";

import { automaticName, isSameName, labelsOf, nameOf, type Speakers } from "./speakers";

// Characters that change the direction of text. They come along when copying from some programs, and
// the API removes them too.
const HIDDEN = /[\u202a-\u202e\u2066-\u2069]/g;

type Props = {
  /** The speaker to name. The window is closed while it is null. */
  number: number | null;
  speakers: Speakers;
  /** `seen` is the name when the window opened. Null means the automatic one. */
  onRename: (number: number, seen: string | null, name: string | null) => void;
  onClose: () => void;
};

export function SpeakerDialog({ number, speakers, onRename, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    if (number !== null) dialog.current?.showModal();
  }, [number]);

  return (
    <dialog ref={dialog} className="card" aria-labelledby="name-speaker" onClose={onClose}>
      {number !== null && (
        <NameForm
          number={number}
          speakers={speakers}
          onSave={(seen, name) => {
            onRename(number, seen, name);
            dialog.current?.close();
          }}
          onCancel={() => dialog.current?.close()}
        />
      )}
    </dialog>
  );
}

type FormProps = {
  number: number;
  speakers: Speakers;
  onSave: (seen: string | null, name: string | null) => void;
  onCancel: () => void;
};

function NameForm({ number, speakers, onSave, onCancel }: FormProps) {
  const [name, setName] = useState(labelsOf(speakers).get(number) ?? "");
  const [seen] = useState(() => nameOf(speakers, number));
  const [error, setError] = useState("");

  const save = (event: SubmitEvent) => {
    event.preventDefault();
    const tidy = name.replace(HIDDEN, "").trim().split(/\s+/).join(" ");
    const others = speakers.items.filter((speaker) => speaker.number !== number);
    if (!tidy) {
      setError("Please enter a name.");
    } else if (
      others.some((other) => isSameName(other.name ?? automaticName(other.number), tidy))
    ) {
      setError("Another speaker already has this name.");
    } else {
      onSave(seen, tidy === automaticName(number) ? null : tidy);
    }
  };

  return (
    <form className="stack" onSubmit={save} noValidate>
      <h2 id="name-speaker">Who is speaking?</h2>
      <div className="field">
        <label htmlFor="speaker-name">Speaker&apos;s name</label>
        <input
          id="speaker-name"
          value={name}
          maxLength={60}
          autoComplete="off"
          aria-describedby="speaker-hint speaker-error"
          aria-invalid={error !== ""}
          onChange={(event) => setName(event.target.value)}
          onFocus={(event) => event.target.select()}
        />
        <p id="speaker-hint" className="hint">
          Shown above everything this person says.
        </p>
      </div>
      <p id="speaker-error" className="error" aria-live="polite">
        {error}
      </p>
      <div className="dialog-actions">
        <button type="button" className="button secondary" onClick={onCancel}>
          Cancel
        </button>
        <button type="submit" className="button">
          Save name
        </button>
      </div>
    </form>
  );
}
