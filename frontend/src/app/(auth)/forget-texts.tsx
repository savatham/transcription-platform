"use client";

import { useEffect } from "react";

import { forgetEverything } from "../(signed-in)/files/[id]/save-queue";

/** Whoever sees a page for signing in is signed out, so no text may stay in this tab. */
export function ForgetTexts() {
  useEffect(forgetEverything, []);
  return null;
}
