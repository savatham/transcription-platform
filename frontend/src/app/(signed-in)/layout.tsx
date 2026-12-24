import Link from "next/link";

import { requireUser } from "@/lib/session";

import { signOut } from "../(auth)/actions";

export default async function SignedInLayout({ children }: { children: React.ReactNode }) {
  const user = await requireUser();

  return (
    <>
      <header className="site-header">
        <Link href="/files" className="brand">
          Transcription platform
        </Link>
        <div className="account">
          <span>{user.email}</span>
          <form action={signOut}>
            <button type="submit" className="button secondary">
              Sign out
            </button>
          </form>
        </div>
      </header>
      <main>{children}</main>
    </>
  );
}
