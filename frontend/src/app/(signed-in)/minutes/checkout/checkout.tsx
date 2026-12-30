"use client";

import Link from "next/link";
import { useState, useTransition } from "react";

import { UNREACHABLE } from "@/lib/api/error";
import type { components } from "@/lib/api/schema";
import { countMinutes, formatPrice } from "@/lib/minutes";

import { payForMinutes } from "../actions";
import { TestModeLabel } from "../test-payment";
import { type Card, CardForm } from "./card-form";

type Props = { chosen: components["schemas"]["PackageResponse"]; email: string };

// The answer comes at once. Without a pause, nobody would see that a payment is being made.
const PROCESSING_MS = 1500;

export function Checkout({ chosen, email }: Props) {
  const [card, setCard] = useState<Card>("accepted");
  const [error, setError] = useState("");
  const [paid, setPaid] = useState<{ reference: string; balance: number } | null>(null);
  const [pending, startTransition] = useTransition();
  const price = formatPrice(chosen.price);

  const pay = () => {
    if (pending) return;
    // Kept until it has worked, even if the page is reloaded: if only the answer got lost, trying
    // again must not pay twice. Each user has their own, because a tab can change accounts.
    const unfinished = `payment ${email} ${chosen.minutes}`;
    const id = sessionStorage.getItem(unfinished) ?? crypto.randomUUID();
    sessionStorage.setItem(unfinished, id);
    const payment = { id, minutes: chosen.minutes, card };
    setError("");
    startTransition(async () => {
      const [result] = await Promise.all([
        payForMinutes(payment).catch(() => ({ error: UNREACHABLE })),
        new Promise((resolve) => setTimeout(resolve, PROCESSING_MS)),
      ]);
      if ("balance" in result) {
        sessionStorage.removeItem(unfinished);
        setPaid({ reference: id.slice(0, 8).toUpperCase(), balance: result.balance });
      } else {
        setError(result.error);
      }
    });
  };

  if (paid) return <Receipt minutes={chosen.minutes} price={price} email={email} {...paid} />;

  return (
    <>
      <p>
        <Link href="/minutes">Back to your minutes</Link>
      </p>
      <div className="checkout">
        <section className="order stack" aria-labelledby="order">
          <h1 id="order">Your order</h1>
          <p className="total">{price}</p>
          <dl className="details">
            <dt>{countMinutes(chosen.minutes)} of transcription</dt>
            <dd>{price}</dd>
            <dt>Total</dt>
            <dd>
              <strong>{price}</strong>
            </dd>
          </dl>
        </section>
        <form
          className="payment stack"
          aria-labelledby="payment"
          onSubmit={(event) => {
            event.preventDefault();
            pay();
          }}
        >
          <div className="progress-line">
            <h2 id="payment">Pay by card</h2>
            <TestModeLabel />
          </div>
          <CardForm card={card} isLocked={pending} onChoose={setCard} />
          <p className="error" role="alert">
            {error}
          </p>
          {/* Not disabled: that would lose the keyboard's place on the page. */}
          <button type="submit" className="button" aria-disabled={pending}>
            {pending ? "Processing payment…" : `Pay ${price}`}
          </button>
          <p className="for-screen-readers" role="status">
            {pending ? "Processing payment…" : ""}
          </p>
          <p className="hint">
            No real money is taken. The sample details can&apos;t be changed, so nobody enters a
            real card by mistake.
          </p>
        </form>
      </div>
    </>
  );
}

type ReceiptProps = {
  minutes: number;
  price: string;
  email: string;
  reference: string;
  balance: number;
};

function Receipt({ minutes, price, email, reference, balance }: ReceiptProps) {
  return (
    <div className="card stack receipt">
      <svg className="success" viewBox="0 0 48 48" aria-hidden="true">
        <circle cx="24" cy="24" r="22" />
        <path d="m14 25 7 7 14-15" />
      </svg>
      {/* The button that had the focus is gone. This also makes screen readers say it. */}
      <h1 tabIndex={-1} ref={(heading) => heading?.focus()}>
        Payment successful
      </h1>
      <p className="notice">
        {countMinutes(minutes)} added. You now have <strong>{countMinutes(balance)}</strong>.
      </p>
      <dl className="details">
        <dt>Amount</dt>
        <dd>{price}</dd>
        <dt>Reference</dt>
        <dd>{reference}</dd>
        <dt>Account</dt>
        <dd className="address">{email}</dd>
      </dl>
      <p className="hint">
        <TestModeLabel /> No real money was taken.
      </p>
      <div className="choices">
        <Link className="button" href="/files">
          Go to your files
        </Link>
        <Link className="button secondary" href="/minutes">
          See your minutes
        </Link>
      </div>
    </div>
  );
}
