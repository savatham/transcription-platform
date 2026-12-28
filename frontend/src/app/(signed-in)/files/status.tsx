import type { components } from "@/lib/api/schema";

type File = components["schemas"]["FileResponse"];
type Transcription = components["schemas"]["TranscriptionStatusResponse"];

/** Where a file is on its way from upload to transcript. */
export type Progress = File["status"] | Transcription["status"];

const LABELS: Record<Progress, string> = {
  checking: "Checking…",
  refused: "Not usable",
  ready: "Ready to transcribe",
  queued: "Queued…",
  processing: "Transcribing…",
  transcribed: "Transcribed",
  failed: "Failed",
};

/** A file is only transcribed once it is ready, so the later status is the one that counts. */
export const progressOf = (file: File, transcription?: Transcription | null): Progress =>
  transcription?.status ?? file.status;

export const isMoving = (progress: Progress) =>
  progress === "checking" || progress === "queued" || progress === "processing";

export function Status({ progress }: { progress: Progress }) {
  return (
    <span className={`status ${progress}`} aria-live="polite">
      {LABELS[progress]}
    </span>
  );
}
