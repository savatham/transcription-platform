import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { requireUser } from "@/lib/session";

import { loadMinutes } from "../load";
import { Checkout } from "./checkout";

export const metadata: Metadata = { title: "Checkout" };

export default async function CheckoutPage({ searchParams }: PageProps<"/minutes/checkout">) {
  const user = await requireUser();
  const asked = Number((await searchParams).minutes);
  const { test_payment: testPayment } = await loadMinutes();
  const chosen = testPayment?.packages.find(({ minutes }) => minutes === asked);
  if (!chosen) redirect("/minutes");

  return <Checkout chosen={chosen} email={user.email} />;
}
