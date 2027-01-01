import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { getApiClient } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { requireUser } from "@/lib/session";

import { LocalTime } from "../../local-time";
import { getFile } from "../get-file";

export const metadata: Metadata = { title: "History" };

const PAGE_SIZE = 50;

type Event = components["schemas"]["FileEventResponse"];

export default async function HistoryPage({
  params,
  searchParams,
}: PageProps<"/files/[id]/history">) {
  const user = await requireUser();
  const file = await getFile((await params).id);
  if (file.access !== "owner") notFound();
  const asked = Math.floor(Number((await searchParams).page));
  const page = asked >= 1 && asked <= 10_000 ? asked : 1;

  const api = await getApiClient();
  const { data: history } = await api.GET("/api/v1/files/{file_id}/history", {
    params: {
      path: { file_id: file.id },
      query: { limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE },
    },
  });
  if (!history) throw new Error("Could not load the history");
  const address = `/files/${file.id}/history`;
  const hasOlder = page * PAGE_SIZE < history.total;

  return (
    <>
      <p className="address">
        <Link href={`/files/${file.id}`}>{file.title}</Link>
      </p>
      <h1>History</h1>
      <div className="card stack">
        <p className="hint">
          Only you can see this. While somebody goes on correcting, they are listed once an hour.
        </p>
        {history.items.length > 0 ? (
          <table className="files">
            <thead>
              <tr>
                <th scope="col">Who</th>
                <th scope="col">What</th>
                <th scope="col">When</th>
              </tr>
            </thead>
            <tbody>
              {history.items.map((event) => (
                <tr key={event.id}>
                  <td className="name">{nameOf(event.by, user.email)}</td>
                  <td className="name">
                    <Description event={event} />
                  </td>
                  <td>
                    <LocalTime iso={event.created_at} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p>{page > 1 ? "There is nothing on this page." : "Nothing has happened yet."}</p>
        )}
      </div>
      {(page > 1 || hasOlder) && (
        <nav className="pages" aria-label="Pages">
          {page > 1 && <Link href={`${address}?page=${page - 1}`}>Newer</Link>}
          {hasOlder && <Link href={`${address}?page=${page + 1}`}>Older</Link>}
        </nav>
      )}
    </>
  );
}

function nameOf(email: string | null, own: string): string {
  if (email === null) return "Somebody without an account now";
  return email === own ? "You" : email;
}

function Description({ event }: { event: Event }) {
  if (event.action === "text_changed") return "Corrected the text";
  if (event.action === "speakers_named") return "Named the speakers";
  if (event.action === "restored") return "Restored the original text";
  if (event.action === "removed") return `Took access away from ${event.email}`;
  const right = event.role === "editor" ? "edit" : "read";
  return (
    <>
      {event.action === "shared"
        ? `Shared with ${event.email}, who can ${right}`
        : `Changed for ${event.email}, who can now ${right}`}
      {event.expires_at && (
        <>
          {" "}
          until <LocalTime iso={event.expires_at} />
        </>
      )}
    </>
  );
}
