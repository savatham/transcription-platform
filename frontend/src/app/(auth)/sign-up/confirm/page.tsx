import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { getPendingVerification } from "@/lib/pending-verification";

import { confirmSignUp } from "../../actions";
import { AuthForm } from "../../auth-form";
import { ResendForm } from "../../resend-form";

export const metadata: Metadata = { title: "Check your email" };

export default async function ConfirmSignUpPage() {
  const pending = await getPendingVerification();
  if (!pending) redirect("/sign-up");

  return (
    <>
      <h1>Check your email</h1>
      <p>
        We sent a code to <strong className="address">{pending.email}</strong>. Enter it to create
        your account.
      </p>
      <AuthForm
        action={confirmSignUp}
        fields={["code"]}
        submitLabel="Create account"
        pendingLabel="Creating account…"
      />
      <ResendForm />
      <p>
        Wrong address? <Link href="/sign-up">Start again</Link>
      </p>
    </>
  );
}
