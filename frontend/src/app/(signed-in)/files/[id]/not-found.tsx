import Link from "next/link";

export default function FileNotFound() {
  return (
    <>
      <h1>File not found</h1>
      <p>It may have been deleted.</p>
      <Link href="/files">All files</Link>
    </>
  );
}
