"use client";

export default function ErrorPage() {
  return (
    <main className="narrow">
      <div className="card">
        <h1>Something went wrong</h1>
        <p>We could not load this page. Please try again in a moment.</p>
        <button type="button" className="button" onClick={() => window.location.reload()}>
          Try again
        </button>
      </div>
    </main>
  );
}
