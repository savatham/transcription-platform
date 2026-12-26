import type { Page } from "@playwright/test";

/** A quiet hum of this size. By default one second is 32,000 bytes. */
export const wav = (size: number, samplesPerSecond = 16_000) => {
  const content = Buffer.alloc(size);
  content.write("RIFF", 0);
  content.writeUInt32LE(size - 8, 4);
  content.write("WAVEfmt ", 8);
  content.writeUInt32LE(16, 16);
  content.writeUInt16LE(1, 20); // uncompressed
  content.writeUInt16LE(1, 22); // one channel
  content.writeUInt32LE(samplesPerSecond, 24);
  content.writeUInt32LE(samplesPerSecond * 2, 28);
  content.writeUInt16LE(2, 32);
  content.writeUInt16LE(16, 34);
  content.write("data", 36);
  content.writeUInt32LE(size - 44, 40);
  for (let i = 44; i + 1 < size; i += 2) content.writeInt16LE((i % 100) * 20, i);
  return content;
};

export const choose = (page: Page, name: string, buffer: Buffer) =>
  page
    .getByLabel("Upload an audio or video file")
    .setInputFiles({ name, mimeType: "", buffer });
