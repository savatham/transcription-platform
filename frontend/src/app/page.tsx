import Link from "next/link";

import { isApiHealthy } from "@/lib/api-health";

export default async function HomePage() {
  const healthy = await isApiHealthy();

  return (
    <main className="hero">
      <h1>Transcription platform</h1>
      <p className="lead">
        Turn audio and video into text, correct it while you listen, and download the result.
      </p>
      <div className="actions">
        <Link href="/sign-up" className="button">
          Create an account
        </Link>
        <Link href="/sign-in" className="button secondary">
          Sign in
        </Link>
      </div>
      {healthy ? (
        <p className="hint">API is healthy</p>
      ) : (
        <p className="hint">
          We can&apos;t reach the API right now. Please try again in a moment.{" "}
          {/* A full page load, so retrying works even if client-side JavaScript failed. */}
          {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
          <a href="/">Try again</a>
        </p>
      )}
    </main>
  );
}
