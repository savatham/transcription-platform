const twoDigits = (value: number) => String(value).padStart(2, "0");

/** A position or length in a recording, for example "0:33" or "1:05:09". */
export function clockTime(seconds: number): string {
  const whole = Math.round(seconds);
  const [hours, minutes] = [Math.floor(whole / 3600), Math.floor(whole / 60) % 60];
  const end = twoDigits(whole % 60);
  return hours > 0 ? `${hours}:${twoDigits(minutes)}:${end}` : `${minutes}:${end}`;
}

/** A limit in words, for example "2 hours" or "90 minutes". */
export function readableDuration(seconds: number): string {
  const units: [number, string][] = [
    [3600, "hour"],
    [60, "minute"],
    [1, "second"],
  ];
  const [unit, name] = units.find(([unit]) => seconds % unit === 0)!;
  const count = seconds / unit;
  return `${count} ${name}${count === 1 ? "" : "s"}`;
}
