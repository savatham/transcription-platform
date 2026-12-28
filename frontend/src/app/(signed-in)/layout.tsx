import Link from "next/link";

import { requireUser } from "@/lib/session";

import { signOut } from "../(auth)/actions";
import { SignOutForm } from "./sign-out-form";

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
          <SignOutForm action={signOut} />
        </div>
      </header>
      <main>{children}</main>
    </>
  );
}
