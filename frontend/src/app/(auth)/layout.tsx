import Link from "next/link";
import { redirect } from "next/navigation";

import { getCurrentUser } from "@/lib/session";

import { ForgetTexts } from "./forget-texts";

export default async function AuthLayout({ children }: { children: React.ReactNode }) {
  if (await getCurrentUser()) redirect("/files");

  return (
    <main className="narrow">
      <ForgetTexts />
      <Link href="/" className="brand">
        Transcription platform
      </Link>
      <div className="card">{children}</div>
    </main>
  );
}
