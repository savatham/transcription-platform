# Database design

> **Draft ER model.** Refine with the first data slice; update this file in the same PR as every migration.

## Conventions
- PostgreSQL. Tables and columns `snake_case`; table names plural.
- Primary keys are UUIDs. Every table has `created_at` and `updated_at` (timestamptz, UTC).
- Foreign keys always declared, with an explicit `ON DELETE` choice. Status columns use a check constraint or enum with the allowed values.
- `NOT NULL` unless null has a defined meaning.
- Index for each real query path; name the query in the migration PR.
- Audio is stored in object storage. The database holds only the storage key and metadata.
- Personal data is minimised, and every user-content table has a documented retention and deletion rule.
- Schema changes only through Alembic migrations (`/write-migration`). The first migration is an empty baseline.
- Constraints get predictable names from the convention in `backend/app/db/base.py`. Name check constraints explicitly.
- Add each module's models to the imports in `backend/migrations/env.py`, or autogenerate and the drift test will not see them.
- The drift test does not compare check constraints. Review those by hand.

## Draft entities
```mermaid
erDiagram
  USER ||--o{ MEDIA_FILE : uploads
  MEDIA_FILE ||--o{ TRANSCRIPTION_JOB : "is processed by"
  TRANSCRIPTION_JOB ||--o| TRANSCRIPT : produces
  TRANSCRIPT ||--o{ SEGMENT : contains
  TRANSCRIPT ||--o{ REVIEW_EVENT : "is audited by"
  TRANSCRIPTION_JOB ||--o{ ASR_USAGE : meters

  USER ||--o{ SESSION : "signs in with"
  USER { uuid id PK
    text email UK "trimmed, lower case"
    text password_hash
    int last_file_number "numbers are never used again" }
  SESSION { uuid id PK
    uuid user_id FK
    bytea token_hash UK
    timestamptz expires_at }
  EMAIL_VERIFICATION { uuid id PK "known only to the browser that asked"
    text email
    text purpose "sign_up or reset_password"
    bytea code_hash
    text password_hash "sign-up only, until the account exists"
    int guesses
    timestamptz expires_at
    timestamptz created_at "forgotten after an hour, at the next code or sign-in" }
  SIGN_IN_ATTEMPT { uuid id PK
    text email "also unknown addresses"
    timestamptz created_at "forgotten after the window" }
  MEDIA_FILE { uuid id PK
    uuid owner_id FK
    text storage_key "never contains the file name"
    text original_filename
    text title "what the user calls it"
    int number "1, 2, 3 for each user, null until it has arrived"
    text content_type
    bigint size_bytes
    text status "uploading, checking, ready, refused or deleted"
    timestamptz uploaded_at "null until it has arrived"
    text problem "why it was refused, for the user"
    float duration_seconds "measured"
    text prepared_key "the compact audio copy" }
  JOB { uuid id PK
    text kind
    uuid subject_id "what it is about, for example a media file"
    timestamptz run_after
    int attempts "the row is deleted when the job is done" }
  TRANSCRIPTION_JOB { uuid id PK
    uuid media_file_id FK
    text status "see job-workflow-states.md"
    text provider
    text provider_request_id
    text failure_reason
    text idempotency_key }
  TRANSCRIPT { uuid id PK
    uuid job_id FK
    text language
    int version }
  SEGMENT { uuid id PK
    uuid transcript_id FK
    numeric start_seconds
    numeric end_seconds
    text speaker
    text text
    real confidence }
  REVIEW_EVENT { uuid id PK
    uuid transcript_id FK
    uuid actor_id FK
    text action
    jsonb change }
  ASR_USAGE { uuid id PK
    uuid job_id FK
    numeric audio_seconds
    text provider }
```

## Open questions
- Ownership model: per user, per team, or per organisation.
- Word-level timings: store per word (large) or keep the vendor response in object storage and store segments only.
- Retention periods for audio, transcripts, and audit events.
