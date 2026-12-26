"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

const EVERY_MS = 3_000;

/**
 * Loads the page's data again once `hasChanged` says so. Asking first matters: a page that is
 * loaded again during an outage is replaced by an error, and a running upload would be lost.
 */
export function AutoRefresh({ hasChanged }: { hasChanged: () => Promise<boolean> }) {
  const router = useRouter();
  useEffect(() => {
    let asking = false;
    const timer = setInterval(async () => {
      if (document.hidden || asking) return;
      asking = true;
      if (await hasChanged().catch(() => false)) router.refresh();
      asking = false;
    }, EVERY_MS);
    return () => clearInterval(timer);
  }, [router, hasChanged]);
  return null;
}
