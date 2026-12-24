import type { Metadata } from "next";
import Link from "next/link";

import { signIn } from "../actions";
import { AuthForm } from "../auth-form";

export const metadata: Metadata = { title: "Sign in" };

export default function SignInPage() {
  return (
    <>
      <h1>Sign in</h1>
      <AuthForm
        action={signIn}
        fields={["email", "password"]}
        submitLabel="Sign in"
        pendingLabel="Signing in…"
      />
      <p>
        <Link href="/forgot-password">Forgot your password?</Link>
      </p>
      <p>
        New here? <Link href="/sign-up">Create an account</Link>
      </p>
    </>
  );
}
