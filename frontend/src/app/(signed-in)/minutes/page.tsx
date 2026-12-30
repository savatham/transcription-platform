import type { Metadata } from "next";
import Link from "next/link";

import { getApiClient } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { countMinutes } from "@/lib/minutes";
import { requireUser } from "@/lib/session";

import { LocalTime } from "../files/local-time";
import { loadMinutes } from "./load";
import { Packages } from "./packages";

export const metadata: Metadata = { title: "Your minutes" };

const PAGE_SIZE = 50;

export default async function MinutesPage({ searchParams }: PageProps<"/minutes">) {
  await requireUser();
  const asked = Math.floor(Number((await searchParams).page));
  const page = asked >= 1 && asked <= 10_000 ? asked : 1;

  const api = await getApiClient();
  const query = { limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE };
  const [{ balance, test_payment: testPayment }, { data: history }] = await Promise.all([
    loadMinutes(),
    api.GET("/api/v1/minutes/history", { params: { query } }),
  ]);
  if (!history) throw new Error("Could not load the history");
  const hasOlder = page * PAGE_SIZE < history.total;

  return (
    <>
      <p>
        <Link href="/files">All files</Link>
      </p>
      <h1>Your minutes</h1>
      <div className="card stack">
        <p className="balance">
          You have <strong>{countMinutes(balance)}</strong> left.
        </p>
        <p className="hint">
          Transcribing uses the length of the recording, rounded up to full minutes. If it fails,
          you get them back.
        </p>
      </div>
      {testPayment ? (
        <Packages packages={testPayment.packages} leftToday={testPayment.left_today} />
      ) : (
        <p className="card">More minutes are not available yet.</p>
      )}
      <section className="card" aria-labelledby="history">
        <h2 id="history">History</h2>
        {history.items.length > 0 ? (
          <HistoryTable items={history.items} />
        ) : (
          <p>{page > 1 ? "There is nothing on this page." : "Nothing has happened yet."}</p>
        )}
      </section>
      {(page > 1 || hasOlder) && (
        <nav className="pages" aria-label="Pages">
          {page > 1 && <Link href={`/minutes?page=${page - 1}`}>Newer</Link>}
          {hasOlder && <Link href={`/minutes?page=${page + 1}`}>Older</Link>}
        </nav>
      )}
    </>
  );
}

type Item = components["schemas"]["HistoryItemResponse"];

function HistoryTable({ items }: { items: Item[] }) {
  return (
    <table className="files">
      <thead>
        <tr>
          <th scope="col">Minutes</th>
          <th scope="col">What for</th>
          <th scope="col">When</th>
        </tr>
      </thead>
      <tbody>
        {items.map((item) => (
          <tr key={item.id}>
            <td>{item.minutes > 0 ? `+${item.minutes}` : `−${-item.minutes}`}</td>
            <td className="name">
              <Reason item={item} />
            </td>
            <td>
              <LocalTime iso={item.created_at} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Reason({ item }: { item: Item }) {
  if (item.reason === "free") return "Free minutes";
  if (item.reason === "test_payment") return "Test payment";
  const file = item.file_id ? (
    <Link href={`/files/${item.file_id}`}>{item.file_title}</Link>
  ) : (
    "a deleted file"
  );
  return item.reason === "returned" ? (
    <>Returned, no transcript: {file}</>
  ) : (
    <>Transcription: {file}</>
  );
}
