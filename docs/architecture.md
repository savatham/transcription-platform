# Architecture

> Draft for confirmation. Open decisions are listed at the bottom; each becomes an ADR before building on it.

## Shape
A **modular monolith** backend plus a separate frontend. One deployable backend with clean internal modules is the simplest thing that scales to an enterprise team. Split into services only when a real scaling or ownership need appears.

```mermaid
flowchart LR
  U[Browser] --> FE[Next.js frontend]
  FE -->|/api/v1 · typed client| API[FastAPI backend]
  API --> DB[(PostgreSQL)]
  API --> OBJ[(Object storage)]
  API -->|enqueue| Q[[Job queue]]
  Q --> W[Worker]
  W --> ASR[[ASR adapter]]
  ASR -->|Deepgram API| DG[Deepgram]
  DG -.->|webhook callback| API
  W --> DB
  W --> OBJ
```

## Responsibilities
| Part | Owns | Must not |
|---|---|---|
| Frontend | Screens, interaction, accessibility, calling the API | Business rules, DB access, vendor SDKs |
| API | Auth, validation, orchestration, the contract | Do slow work inline |
| Worker | Slow work: submit audio, ingest results, exports | Serve HTTP |
| ASR adapter | Translate our model ⇄ the vendor's | Leak vendor types into the rest of the app |
| PostgreSQL | Metadata, jobs, transcripts, audit trail | Hold audio bytes |
| Object storage | Audio files and large artefacts | Hold business state |

## Main flow: upload to approved transcript
1. User chooses a file. The client validates type and size, then uploads (directly to storage with a short-lived signed URL, or through the API for small files).
2. API stores a `media_file`, creates a `transcription_job` in state `uploaded`, moves it to `queued`, returns the job ID.
3. A worker takes the job, marks it `processing`, and calls the ASR adapter, which submits the audio to Deepgram asynchronously with a callback URL.
4. Deepgram calls the webhook. The API verifies it, stores the transcript, and moves the job to `transcribed`. A reconciliation job covers callbacks that never arrive.
5. The UI shows status as it changes (polling first; server-sent events if needed).
6. A reviewer opens the transcript (`in_review`), edits text and speaker labels with the audio alongside, every change audited, then approves.
7. An approved transcript can be exported (formats to be defined in the product brief).

States and transitions: [job-workflow-states.md](job-workflow-states.md).

## Cross-cutting
- **Contract:** `/api/v1`, OpenAPI generated from code, typed client generated for the frontend. Breaking changes need a new version path.
- **Errors:** one error shape everywhere (see coding standards).
- **Observability:** structured JSON logs with request and job IDs; health endpoint; metrics and error tracking added by their own slice. Never log audio or transcript text.
- **Idempotency:** job creation accepts an idempotency key; webhook handling is idempotent.
- **Config:** environment variables only; same images in every environment.
- **Cost control:** audio minutes are metered per job and per user, with limits enforced before calling the vendor.

## Open decisions (each needs an ADR)
1. Authentication: OIDC/SSO provider vs built-in accounts. Enterprise default: SSO.
2. Job queue: Redis with Arq/Celery vs a PostgreSQL-backed queue (fewer moving parts at low volume).
3. Object storage: S3-compatible service; which cloud.
4. Browser-to-API path: Next.js rewrites to a single origin (simpler cookies and CORS) vs direct calls.
5. Deployment target (container service, VM, Kubernetes) and environments.
6. Live (streaming) transcription: in scope or not. It changes the architecture (WebSockets), so decide early.
7. Multi-tenancy and roles (who can see whose audio).
