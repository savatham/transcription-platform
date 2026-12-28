import type { components } from "@/lib/api/schema";

type FileStatus = components["schemas"]["FileResponse"]["status"];

const LABELS: Record<FileStatus, string> = {
  checking: "Checking…",
  ready: "Ready",
  refused: "Not usable",
};

export const countChecking = (files: { status: FileStatus }[]) =>
  files.filter((file) => file.status === "checking").length;

export function Status({ status }: { status: FileStatus }) {
  return <span className={`status ${status}`}>{LABELS[status]}</span>;
}
