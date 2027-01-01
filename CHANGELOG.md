# Changelog

All notable changes are recorded here, following [Keep a Changelog](https://keepachangelog.com/) and semantic versioning. Generated from conventional commits by the `/release` skill.

## [Unreleased]

### Added
- Share a file with other people who have an account, to read it or also to correct it, with a last day if you like. They find it under "Shared with me". The history of a file tells its owner who got access and who corrected the text. Links to a recording work for only 10 minutes, and the player renews them by itself. A text has an upper limit, so that nobody can make it too large to open.
- Transcription minutes: every account has 10 free ones. The cost is shown before a transcription starts, and minutes come back if it fails. For trying the app, more can be bought on a payment page with sample cards and no real money (`TEST_PAYMENTS=true`). A daily limit for the whole site keeps the costs in check.
- Name the speakers of a transcript. The names also appear in downloads.
- Correct a transcript as in a word processor: type anywhere, split and join paragraphs, find and replace, and give paragraphs to another speaker. Changes save by themselves, can be undone, and keep the words in time with the sound. The original text can always be restored.
- Download a transcript as a text, PDF or Word file, with or without speaker names and times.
- Real transcripts from Deepgram (`ASR_PROVIDER=deepgram`), in English with speakers and word times. Recordings are kept out of the training of their models.
- Play a transcript with a ball that bounces from word to word in time with the sound. Select a word to jump to it, change the speed, and let the text scroll along.
- Transcribe a file with one button, follow its status, and read the text with speakers and times. Failed files say why and can be tried again. Uses a free test engine (`ASR_PROVIDER=fake`) that makes up the text; the real one comes next.
- Every file has a number and a clear status, and its own page: play the sound or video, download the recording, rename or delete it.
- Delete a file for good, or cancel its upload. The stored recording is deleted too.
- Uploaded files are checked in the background: the real length is shown, and files that are too long (2 hours by default), silent or damaged are refused with the reason. A compact audio copy is stored for transcription and playback.
- Upload one audio or video file of up to 2 GB, with progress, and see it in "Your files". The size limit and file types are settings.
- Local file storage (SeaweedFS), which works like Amazon S3.
- Sign up, sign in and sign out with email and password. A code sent by email proves the address before the account is created, and replaces a forgotten password.
- Local test inbox (Mailpit) at http://127.0.0.1:8025.
- One error shape for every API error, a request ID on every response, JSON logs, and settings checked at startup.
- Typed API client generated from the committed contract (`contract/openapi.json`), with checks that fail when either is out of date.
- Database foundation: SQLAlchemy, Alembic migrations, and a readiness check at `/api/v1/health/ready`.
- Next.js frontend with a page that shows whether the API is reachable.
- Project scaffold: Claude Code configuration, CI, documentation, minimal FastAPI backend.
