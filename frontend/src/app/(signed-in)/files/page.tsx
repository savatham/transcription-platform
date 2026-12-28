import type { Metadata } from "next";

import { requireUser } from "@/lib/session";

export const metadata: Metadata = { title: "Your files" };

export default async function FilesPage() {
  await requireUser();

  return (
    <>
      <h1>Your files</h1>
      <div className="card empty">
        <p>You have no files yet.</p>
      </div>
    </>
  );
}
