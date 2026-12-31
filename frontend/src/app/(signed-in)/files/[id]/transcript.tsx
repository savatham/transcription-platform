import type { components } from "@/lib/api/schema";

import { startTranscription } from "../actions";
import type { Progress } from "../status";
import { TranscribeButton } from "../transcribe-button";
import type { Access } from "./text";
import { TranscriptEditor } from "./transcript-editor";

type Props = {
  id: string;
  title: string;
  access: Access;
  progress: Progress;
  minutes: number;
  balance: number;
  canGetMore: boolean;
  transcription: components["schemas"]["TranscriptionResponse"] | null;
};

export function Transcript(props: Props) {
  const { id, title, access, progress, minutes, balance, canGetMore, transcription } = props;
  const isOwner = access === "owner";
  const segments = transcription?.segments ?? [];
  const hasText = progress === "transcribed" && segments.length > 0;
  return (
    <section className={hasText ? "desk" : "card stack"} aria-labelledby="transcript">
      <h2 id="transcript" className={hasText ? "for-screen-readers" : ""}>
        Transcript
      </h2>
      {progress === "ready" && (
        <p>{isOwner ? "Turn this recording into text." : "There is no text for this file yet."}</p>
      )}
      {(progress === "queued" || progress === "processing") && (
        <p>We are working on it. The text appears here by itself, and you can leave this page.</p>
      )}
      {transcription?.problem && <p className="error">{transcription.problem}</p>}
      {isOwner && (
        <TranscribeButton
          title={title}
          progress={progress}
          minutes={minutes}
          balance={balance}
          canGetMore={canGetMore}
          action={startTranscription.bind(null, id)}
        />
      )}
      {transcription?.is_test && (
        <p className="notice">
          <strong>Test transcript.</strong> This text is made up. It is not what was said.
        </p>
      )}
      {progress === "transcribed" && segments.length === 0 && (
        <p>We found no speech in this recording.</p>
      )}
      {transcription && hasText && (
        <TranscriptEditor
          key={access} // starts anew if the owner changes it meanwhile
          id={id}
          access={access}
          transcription={transcription}
        />
      )}
    </section>
  );
}
