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
  W --> DB
  W --> OBJ
```

## Responsibilities
| Part | Owns | Must not |
|---|---|---|
| Frontend | Screens, interaction, accessibility, calling the API | Business rules, DB access, vendor SDKs |
| API | Auth, validation, orchestration, the contract | Do slow work inline |
| Worker | Slow work: check and prepare media, transcribe, large exports | Serve HTTP |
| ASR adapter | Translate our model ⇄ the vendor's | Leak vendor types into the rest of the app |
| PostgreSQL | Metadata, jobs, transcripts, audit trail | Hold audio bytes |
| Object storage | Audio files and large artefacts | Hold business state |

## Main flow: upload to approved transcript
1. User chooses a file. The client validates type and size, then uploads directly to storage with a short-lived signed URL.
2. API stores a `media_file`. A worker checks it and makes a compact audio copy.
3. The user sees what it costs and presses Transcribe. API takes the minutes and creates one `transcription` for the file in state `queued`, together with its job ([ADR 0009](decisions/0009-minutes.md)).
4. A worker takes the job, marks it `processing`, hands the audio copy to the ASR adapter, waits for the answer, stores the text and marks it `transcribed`. `ASR_PROVIDER` chooses between Deepgram and a free fake one.
5. The UI shows status as it changes (polling first; server-sent events if needed). The file page plays the recording and moves a ball over the words, always from the player's own position, so the two cannot drift apart.
6. The user corrects the whole text in one editor, with the recording alongside ([ADR 0008](decisions/0008-whole-text-editor.md)). Speakers can be named, and paragraphs can be given to another speaker ([ADR 0007](decisions/0007-speakers.md)). A review state with approval and an audit trail is planned.
7. A finished transcript can be downloaded as text, Word or PDF. The API makes the file on request and stores nothing: one transcript of two hours takes about a second. Exports of many files at once belong in the worker.

States and transitions: [job-workflow-states.md](job-workflow-states.md).

## Cross-cutting
- **Contract:** `/api/v1`, OpenAPI generated from code, typed client generated for the frontend. Breaking changes need a new version path.
- **Errors:** one error shape everywhere (see coding standards).
- **Observability:** structured JSON logs with request and job IDs; health endpoint; metrics and error tracking added by their own slice. Never log audio or transcript text.
- **Idempotency:** job creation accepts an idempotency key; webhook handling is idempotent.
- **Config:** environment variables only; same images in every environment.
- **Access:** a file belongs to one user, who can share it as viewer or editor. `media/access.py` decides, inside every query ([ADR 0010](decisions/0010-sharing-files.md)).
- **Cost control:** every transcription takes minutes from its user, and the whole site has a daily limit. Both are checked before the vendor is called.

## Open decisions (each needs an ADR)
1. Authentication: OIDC/SSO provider vs built-in accounts. Enterprise default: SSO.
2. ~~Job queue~~: decided in [ADR 0004](decisions/0004-background-jobs-and-ffmpeg.md).
3. Object storage: which S3-compatible cloud service.
4. Browser-to-API path: Next.js rewrites to a single origin (simpler cookies and CORS) vs direct calls.
5. Deployment target (container service, VM, Kubernetes) and environments.
6. Live (streaming) transcription: in scope or not. It changes the architecture (WebSockets), so decide early.
7. Teams. Sharing one file with one person is decided in [ADR 0010](decisions/0010-sharing-files.md).
