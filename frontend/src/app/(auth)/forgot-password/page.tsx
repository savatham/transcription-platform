import type { Metadata } from "next";
import Link from "next/link";

import { requestPasswordReset } from "../actions";
import { AuthForm } from "../auth-form";

export const metadata: Metadata = { title: "Forgot your password?" };

export default function ForgotPasswordPage() {
  return (
    <>
      <h1>Forgot your password?</h1>
      <p>Enter your email address and we will send you a code to choose a new one.</p>
      <AuthForm
        action={requestPasswordReset}
        fields={["email"]}
        submitLabel="Continue"
        pendingLabel="Sending the code…"
      />
      <p>
        <Link href="/sign-in">Back to sign in</Link>
      </p>
    </>
  );
}
