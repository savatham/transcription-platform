"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { getApiClient, SESSION_COOKIE } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import {
  clearPendingVerification,
  getPendingVerification,
  savePendingVerification,
} from "@/lib/pending-verification";
import { keepSessionCookie } from "@/lib/session";

export type AuthState = { email: string; error: string; notice?: string };

type ApiError = components["schemas"]["ErrorResponse"];

const UNREACHABLE = "We can't reach the service right now. Please try again in a moment.";

const text = (form: FormData, name: string) => String(form.get(name) ?? "");

/** Runs an API call and returns the message to show, or null if it worked. */
async function errorFrom(call: () => Promise<ApiError | undefined>): Promise<string | null> {
  try {
    return (await call())?.error.message ?? null;
  } catch (error) {
    // Only the kind of error: nothing the user typed may reach the logs.
    console.error(`Account request failed: ${error instanceof Error ? error.name : "unknown"}`);
    return UNREACHABLE;
  }
}

export async function signIn(_previous: AuthState, form: FormData): Promise<AuthState> {
  const email = text(form, "email");
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const body = { email, password: text(form, "password") };
    const result = await api.POST("/api/v1/auth/sign-in", { body });
    if (!result.error) await keepSessionCookie(result.response);
    return result.error;
  });
  if (error) return { email, error };
  redirect("/files");
}

export async function signUp(_previous: AuthState, form: FormData): Promise<AuthState> {
  const email = text(form, "email");
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const body = { email, password: text(form, "password") };
    const result = await api.POST("/api/v1/auth/sign-up", { body });
    if (result.data) await savePendingVerification({ id: result.data.verification_id, email });
    return result.error;
  });
  if (error) return { email, error };
  redirect("/sign-up/confirm");
}

export async function confirmSignUp(_previous: AuthState, form: FormData): Promise<AuthState> {
  const pending = await getPendingVerification();
  if (!pending) redirect("/sign-up");

  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const body = { verification_id: pending.id, code: text(form, "code") };
    const result = await api.POST("/api/v1/auth/sign-up/confirm", { body });
    if (!result.error) await keepSessionCookie(result.response);
    return result.error;
  });
  if (error) return { email: pending.email, error };
  await clearPendingVerification();
  redirect("/files");
}

export async function requestPasswordReset(
  _previous: AuthState,
  form: FormData,
): Promise<AuthState> {
  const email = text(form, "email");
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const result = await api.POST("/api/v1/auth/password-reset", { body: { email } });
    if (result.data) await savePendingVerification({ id: result.data.verification_id, email });
    return result.error;
  });
  if (error) return { email, error };
  redirect("/reset-password");
}

export async function resetPassword(_previous: AuthState, form: FormData): Promise<AuthState> {
  const pending = await getPendingVerification();
  if (!pending) redirect("/forgot-password");

  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const body = {
      verification_id: pending.id,
      code: text(form, "code"),
      password: text(form, "password"),
    };
    const result = await api.POST("/api/v1/auth/password-reset/confirm", { body });
    if (!result.error) await keepSessionCookie(result.response);
    return result.error;
  });
  if (error) return { email: pending.email, error };
  await clearPendingVerification();
  redirect("/files");
}

export async function resendCode(): Promise<AuthState> {
  const pending = await getPendingVerification();
  if (!pending) redirect("/sign-up");

  const { email } = pending;
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const body = { verification_id: pending.id };
    const result = await api.POST("/api/v1/auth/resend-code", { body });
    if (result.data) await savePendingVerification({ id: result.data.verification_id, email });
    return result.error;
  });
  if (error) return { email, error };
  return { email, error: "", notice: "We sent a new code. The old one no longer works." };
}

export async function signOut(): Promise<void> {
  const api = await getApiClient();
  const { response } = await api.POST("/api/v1/auth/sign-out");
  // Never claim to be signed out while the session still works on the server.
  if (!response.ok) throw new Error(`Sign-out failed: status ${response.status}`);
  (await cookies()).delete(SESSION_COOKIE);
  redirect("/sign-in");
}
