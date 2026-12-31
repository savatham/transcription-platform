import { useRef } from "react";

import { LocalTime } from "../local-time";
import type { Share, ShareRequest } from "./share-actions";

type Props = {
  /** Null until they are loaded. */
  shares: Share[] | null;
  isBusy: boolean;
  onChange: (share: Share, role: ShareRequest["role"]) => void;
  onRemove: (share: Share) => void;
};

export function ShareList({ shares, isBusy, onChange, onRemove }: Props) {
  const heading = useRef<HTMLHeadingElement>(null);
  if (!shares) return null;
  return (
    <section className="stack" aria-labelledby="people">
      <h3 id="people" ref={heading} tabIndex={-1}>
        People with access
      </h3>
      {shares.length === 0 && <p>Only you.</p>}
      <ul className="people">
        {shares.map((share) => (
          <li key={share.id}>
            <span className="address">{share.email}</span>
            {share.hasEnded ? (
              <span className="hint">Access has ended</span>
            ) : (
              <select
                aria-label={`What ${share.email} can do`}
                value={share.role}
                aria-disabled={isBusy} // disabled would lose the keyboard's place
                onChange={(event) => {
                  if (!isBusy) onChange(share, event.target.value as Share["role"]);
                }}
              >
                <option value="viewer">Can read</option>
                <option value="editor">Can edit</option>
              </select>
            )}
            <button
              type="button"
              className="button danger"
              aria-label={`Remove ${share.email}`}
              aria-disabled={isBusy}
              onClick={() => {
                if (isBusy) return;
                heading.current?.focus(); // this button goes away
                onRemove(share);
              }}
            >
              Remove
            </button>
            {share.expires_at && !share.hasEnded && (
              <span className="hint">
                Until <LocalTime iso={share.expires_at} />
              </span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
