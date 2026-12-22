import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "Transcription platform",
  description: "Upload audio, review the transcript, and export it.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
