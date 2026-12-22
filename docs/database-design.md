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

  USER { uuid id PK "or external subject ID if SSO" }
  MEDIA_FILE { uuid id PK
    uuid owner_id FK
    text storage_key
    text original_filename
    text content_type
    bigint size_bytes
    numeric duration_seconds }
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
- Users: own table vs external identity only (depends on the auth ADR).
- Ownership model: per user, per team, or per organisation.
- Word-level timings: store per word (large) or keep the vendor response in object storage and store segments only.
- Retention periods for audio, transcripts, and audit events.
