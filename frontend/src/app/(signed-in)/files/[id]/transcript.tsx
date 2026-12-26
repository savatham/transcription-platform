import type { components } from "@/lib/api/schema";
import { clockTime } from "@/lib/duration";

import { startTranscription } from "../actions";
import type { Progress } from "../status";
import { TranscribeButton } from "../transcribe-button";

type Props = {
  id: string;
  title: string;
  progress: Progress;
  transcription: components["schemas"]["TranscriptionResponse"] | null;
};

export function Transcript({ id, title, progress, transcription }: Props) {
  const segments = transcription?.segments ?? [];
  return (
    <section className="card stack" aria-labelledby="transcript">
      <h2 id="transcript">Transcript</h2>
      {progress === "ready" && <p>Turn this recording into text.</p>}
      {(progress === "queued" || progress === "processing") && (
        <p>We are working on it. The text appears here by itself, and you can leave this page.</p>
      )}
      {transcription?.problem && <p className="error">{transcription.problem}</p>}
      <TranscribeButton
        title={title}
        progress={progress}
        action={startTranscription.bind(null, id)}
      />
      {transcription?.is_test && (
        <p className="notice">
          <strong>Test transcript.</strong> This text is made up. It is not what was said.
        </p>
      )}
      {progress === "transcribed" && segments.length === 0 && (
        <p>We found no speech in this recording.</p>
      )}
      {segments.length > 0 && (
        <ol className="transcript">
          {segments.map((segment, position) => (
            <li key={position}>
              <p className="speaker">
                Speaker {segment.speaker}{" "}
                <span>{clockTime(Math.floor(segment.start_seconds))}</span>
              </p>
              <p>{segment.text}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
