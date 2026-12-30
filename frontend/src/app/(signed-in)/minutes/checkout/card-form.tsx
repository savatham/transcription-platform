import type { components } from "@/lib/api/schema";

export type Card = components["schemas"]["TestPaymentRequest"]["card"];

const CARDS: { card: Card; label: string; number: string }[] = [
  { card: "accepted", label: "Card that is accepted", number: "4242 4242 4242 4242" },
  { card: "declined", label: "Card that is declined", number: "4000 0000 0000 0002" },
];

type Props = { card: Card; isLocked: boolean; onChoose: (card: Card) => void };

/** Looks like a card form, but only shows sample details, so that nobody enters a real card. */
export function CardForm({ card, isLocked, onChoose }: Props) {
  const number = CARDS.find((sample) => sample.card === card)?.number ?? "";
  return (
    <>
      <fieldset className="downloads">
        <legend>Sample card</legend>
        {CARDS.map((sample) => (
          <label key={sample.card} className="sample-card">
            <input
              type="radio"
              name="card"
              checked={sample.card === card}
              aria-disabled={isLocked}
              onChange={() => !isLocked && onChoose(sample.card)}
            />
            <span>{sample.label}</span>
            <span className="hint">•••• {sample.number.slice(-4)}</span>
          </label>
        ))}
      </fieldset>
      <SampleField id="card-number" label="Card number" value={number} />
      <div className="field-pair">
        <SampleField id="card-expiry" label="Expiry date" value="12 / 34" />
        <SampleField id="card-code" label="Security code" value="123" />
      </div>
      <SampleField id="card-name" label="Name on card" value="Sample Customer" />
    </>
  );
}

function SampleField({ id, label, value }: { id: string; label: string; value: string }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} value={value} readOnly autoComplete="off" />
    </div>
  );
}
