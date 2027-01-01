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
  MEDIA_FILE ||--o| TRANSCRIPTION : "is transcribed by"
  TRANSCRIPTION ||--o{ SEGMENT : "was heard as"
  TRANSCRIPTION ||--o{ PARAGRAPH : "is corrected as"
  USER |o--o{ PARAGRAPH : "changed last"
  TRANSCRIPTION ||--o{ REVIEW_EVENT : "is audited by (planned)"
  USER ||--o{ MINUTES_ENTRY : "has as balance"
  MEDIA_FILE |o--o{ MINUTES_ENTRY : "was charged for"
  MEDIA_FILE ||--o{ FILE_SHARE : "is shared through"
  USER |o--o{ FILE_SHARE : "has access through"
  MEDIA_FILE ||--o{ FILE_EVENT : "has as history"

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
  TRANSCRIPTION { uuid id PK
    uuid media_file_id FK "unique: at most one for each file"
    text status "see job-workflow-states.md"
    text problem "why it failed, for the user"
    text engine "null until transcribed"
    text language
    float audio_seconds
    jsonb speaker_names "by speaker number, only those the user named"
    int speakers_version "counts the changes"
    int text_version "counts the changes" }
  SEGMENT { uuid id PK
    uuid transcription_id FK
    int position "unique within its transcription"
    int speaker "1, 2, 3 in the order they first speak"
    text text
    float start_seconds
    float end_seconds
    jsonb words "text, start and end of each word"
    text edited_text "no longer read, like the next two"
    jsonb edited_words
    int version }
  PARAGRAPH { uuid transcription_id PK, FK
    uuid id PK "chosen by the browser for new ones"
    int position
    int speaker
    jsonb words "text, start and end of each word"
    float start_seconds
    float end_seconds
    int version "text_version when it was last changed"
    bool is_removed "hidden, so that undo can bring it back"
    uuid changed_by FK "null if nobody has changed it" }
  REVIEW_EVENT { uuid id PK
    uuid transcription_id FK
    uuid actor_id FK
    text action
    jsonb change }
  MINUTES_ENTRY { uuid id PK "chosen by the browser for test payments"
    uuid user_id FK
    int minutes "below zero when used"
    text reason "free, test_payment, transcription or returned"
    uuid transcription_id "no foreign key: the entry outlives it"
    uuid media_file_id FK "null once the file is gone"
    timestamptz created_at }
  FILE_SHARE { uuid id PK
    uuid media_file_id FK "unique together with email"
    text email "what the owner typed, also without an account"
    uuid user_id FK "null if the address had no account"
    text role "viewer or editor"
    timestamptz expires_at "null for no end" }
  FILE_EVENT { uuid id PK
    uuid media_file_id FK
    uuid actor_id FK "null once that user is gone"
    text action "shared, changed or removed"
    text email
    text role
    timestamptz expires_at
    timestamptz created_at }
```

Words are stored inside their segment because they are always read and changed together. `segments` always keep what the engine heard. The first correction copies them to `paragraphs`, which are the text from then on ([ADR 0008](decisions/0008-whole-text-editor.md)). A balance of minutes is the sum of `minutes_entries`, which are never changed ([ADR 0009](decisions/0009-minutes.md)). Who a file is shared with, and the history of who got access and who changed the text, are deleted together with the file ([ADR 0010](decisions/0010-sharing-files.md)). Speaker names belong to the whole transcript ([ADR 0007](decisions/0007-speakers.md)). The text of a deleted file is deleted by the worker within seconds; the `media_files` row follows later.

## Open questions
- Teams or organisations as owners. For now a file has one owner, who can share it.
- Retention periods for audio, transcripts, and audit events.
