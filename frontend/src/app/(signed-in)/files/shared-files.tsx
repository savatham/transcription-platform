import Link from "next/link";

import { clockTime } from "@/lib/duration";

import type { ListedFile } from "./load";
import { LocalTime } from "./local-time";
import { Status } from "./status";

/** What others share with this user. */
export function SharedFiles({ files }: { files: ListedFile[] }) {
  return (
    <div className="card">
      <table className="files">
        <thead>
          <tr>
            <th scope="col">Length</th>
            <th scope="col">Name</th>
            <th scope="col">Status</th>
            <th scope="col">Shared by</th>
            <th scope="col">You can</th>
          </tr>
        </thead>
        <tbody>
          {files.map((file) => (
            <tr key={file.id}>
              <td>{file.duration_seconds === null ? "–" : clockTime(file.duration_seconds)}</td>
              <td className="name">
                <Link href={`/files/${file.id}`}>{file.title}</Link>
              </td>
              <td>
                <Status progress={file.progress} />
              </td>
              <td className="sharer">{file.shared_by}</td>
              <td>
                {file.access === "editor" ? "Edit" : "Read"}
                {file.shared_until && (
                  <>
                    {" "}
                    until <LocalTime iso={file.shared_until} />
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
