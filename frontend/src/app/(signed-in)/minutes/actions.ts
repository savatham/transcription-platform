"use server";

import { revalidatePath } from "next/cache";

import { getApiClient } from "@/lib/api/client";
import { errorFrom } from "@/lib/api/error";
import type { components } from "@/lib/api/schema";

type Payment = components["schemas"]["TestPaymentRequest"];
type Result = { error: string } | { error: null; balance: number };

/** Safe to repeat with the same ID. */
export async function payForMinutes(payment: Payment): Promise<Result> {
  let balance = 0;
  const error = await errorFrom(async () => {
    const api = await getApiClient();
    const answer = await api.POST("/api/v1/minutes/test-payments", { body: payment });
    if (answer.data) balance = answer.data.balance;
    return answer.error;
  });
  if (error) return { error };
  revalidatePath("/minutes");
  return { error: null, balance };
}
