import type { Metadata } from "next";
import Link from "next/link";

import { signUp } from "../actions";
import { AuthForm } from "../auth-form";

export const metadata: Metadata = { title: "Create an account" };

export default function SignUpPage() {
  return (
    <>
      <h1>Create an account</h1>
      <p>We will send a code to your email address to check that it is yours.</p>
      <AuthForm
        action={signUp}
        fields={["email", "new-password"]}
        submitLabel="Continue"
        pendingLabel="Sending the code…"
      />
      <p>
        Already have an account? <Link href="/sign-in">Sign in</Link>
      </p>
    </>
  );
}
