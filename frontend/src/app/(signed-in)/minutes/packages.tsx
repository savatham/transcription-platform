import Link from "next/link";

import type { components } from "@/lib/api/schema";
import { countMinutes, formatPrice } from "@/lib/minutes";

import { TestModeLabel } from "./test-payment";

type Props = { packages: components["schemas"]["PackageResponse"][]; leftToday: number };

export function Packages({ packages, leftToday }: Props) {
  return (
    <section className="card stack" aria-labelledby="more">
      <h2 id="more">Get more minutes</h2>
      <ul className="packages">
        {packages.map(({ minutes, price }) => (
          <li key={minutes}>
            <span>{countMinutes(minutes)}</span>
            <strong>{formatPrice(price)}</strong>
            {minutes <= leftToday ? (
              <Link
                className="button"
                href={`/minutes/checkout?minutes=${minutes}`}
                aria-label={`Buy ${countMinutes(minutes)}`}
              >
                Buy
              </Link>
            ) : (
              <span className="hint">Available again tomorrow</span>
            )}
          </li>
        ))}
      </ul>
      <p className="hint">
        <TestModeLabel /> No real money is taken.{" "}
        {leftToday > 0
          ? `You can add ${countMinutes(leftToday)} more today.`
          : "You can add more tomorrow."}
      </p>
    </section>
  );
}
