import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { getPendingVerification } from "@/lib/pending-verification";

import { resetPassword } from "../actions";
import { AuthForm } from "../auth-form";
import { ResendForm } from "../resend-form";

export const metadata: Metadata = { title: "Choose a new password" };

export default async function ResetPasswordPage() {
  const pending = await getPendingVerification();
  if (!pending) redirect("/forgot-password");

  return (
    <>
      <h1>Choose a new password</h1>
      <p>
        If <strong className="address">{pending.email}</strong> has an account, we sent a code to
        it. Saving a new password signs you out everywhere else.
      </p>
      <AuthForm
        action={resetPassword}
        fields={["code", "new-password"]}
        submitLabel="Save password"
        pendingLabel="Saving…"
      />
      <ResendForm />
      <p>
        Wrong address? <Link href="/forgot-password">Start again</Link>
      </p>
    </>
  );
}
