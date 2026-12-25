const UNITS = ["bytes", "KB", "MB", "GB"];

/** For example 1536 becomes "1.5 KB". */
export function readableSize(bytes: number): string {
  const step = Math.min(Math.floor(Math.log2(Math.max(bytes, 1)) / 10), UNITS.length - 1);
  return `${Number((bytes / 1024 ** step).toFixed(1))} ${UNITS[step]}`;
}
