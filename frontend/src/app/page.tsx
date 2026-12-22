import { isApiHealthy } from "@/lib/api-health";

export default async function HomePage() {
  const healthy = await isApiHealthy();

  return (
    <main>
      <h1>Transcription platform</h1>
      {healthy ? (
        <p>API is healthy</p>
      ) : (
        <>
          <p>We can&apos;t reach the API right now. Please try again in a moment.</p>
          {/* A full page load, so retrying works even if client-side JavaScript failed. */}
          {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
          <a href="/">Try again</a>
        </>
      )}
    </main>
  );
}
