# Transcription job lifecycle

The job state machine is the core of the workflow. Implement transitions in one place (the job service) so no other code sets `status` directly. Every transition is logged with the job ID.

| State | Meaning | Next states |
|---|---|---|
| `uploaded` | File stored, job record created | `queued`, `cancelled`, `failed` |
| `queued` | Accepted, waiting for a worker | `processing`, `cancelled`, `failed` |
| `processing` | Submitted to the ASR vendor, awaiting the result | `transcribed`, `failed`, `cancelled` |
| `transcribed` | Transcript stored, ready for human review | `in_review` |
| `in_review` | A reviewer is editing | `approved`, `transcribed` (released without finishing) |
| `approved` | Reviewed and accepted | `exported`, `in_review` (reopened, audited) |
| `exported` | Delivered in the requested format | `approved` (re-export) |
| `failed` | Ended with a safe, user-readable `failure_reason` and a `retryable` flag | `queued` (retry) |
| `cancelled` | Stopped by the user | none |

**Built so far (#26):** `queued`, `processing`, `transcribed` and `failed`, on the `transcriptions` table. The upload states are on `media_files`. Temporary failures are repeated by the job queue ([ADR 0004](decisions/0004-background-jobs-and-ffmpeg.md)) while the state stays `processing`. The rest of the table is planned.

## Rules
- Illegal transitions raise a domain error. Cover every illegal pair with a table-driven unit test; this is the one place exhaustive unit tests are worth it.
- Entering `processing` is idempotent: re-submitting must not create a second vendor request or a second charge.
- A job stuck in `processing` longer than the configured timeout is reconciled (ask the vendor, then `transcribed` or `failed`).
- Retries are bounded and counted. After the limit the job stays `failed` for a human to decide.
- Reopening an `approved` transcript creates an audit event and a new transcript version.
- Failure reasons shown to users never contain vendor internals, stack traces, or content.
