---
name: deepgram-asr
description: "Rules for integrating Deepgram speech-to-text: adapter boundary, SDK version pinning, response mapping, async callbacks, retries, cost and privacy limits, and test doubles. Use for any task touching transcription code."
---

# Deepgram integration rules

Detail and rationale: `docs/deepgram-integration.md`.

## Before writing any code
1. **Check the pinned SDK version** (`pip show deepgram-sdk` inside the backend container, or `backend/pyproject.toml`). The Deepgram Python SDK's call style changed completely between major versions (older: `deepgram.listen.rest.v("1").transcribe_url(...)`; newer: `client.listen.v1.media.transcribe_url(...)`). Never mix styles.
2. **Look up the docs for that exact version** with the Context7 MCP or the official Deepgram docs. Do not write calls from memory.

## Boundary
- All vendor code lives in `backend/app/integrations/asr/deepgram/`. The rest of the app depends only on the interface in `backend/app/integrations/asr/base.py` (submit audio, get a result in our own model).
- Map the vendor response to our domain model immediately: segments with `start`, `end`, `text`, `speaker`, `confidence`, and word timings. Vendor types never leave the adapter. Keep the raw response only if the design says so, in object storage, not in log lines.
- A `FakeAsrAdapter` (deterministic, instant) is used for unit tests, integration tests, and routine e2e runs.

## Request defaults
Use the current recommended model from `docs/deepgram-integration.md` (configured by `DEEPGRAM_MODEL`, never hard-coded). Typical options: `smart_format`, `utterances`, `diarize` when speakers matter, `language`. Authentication header is `Authorization: Token <key>`, not `Bearer`.

## Long files
Use asynchronous processing: submit with a `callback` URL (webhook) or poll. A webhook endpoint must verify the request, be idempotent (the same callback may arrive twice), and only update job state. Pair it with a reconciliation job for callbacks that never arrive.

## Reliability and cost
- Timeouts on every call. Retry only transient failures (timeouts, 408, 429, 5xx) with exponential backoff and a cap. Never retry 4xx validation errors.
- Idempotency: a job submitted twice must not be billed twice. Check state before submitting.
- Enforce per-user and global limits on audio minutes before calling the vendor; record minutes used per job.
- Surface vendor failures as a clear job state (`failed` with a safe reason), never a hang.

## Privacy
Never log audio, transcripts, or API keys. Redact in error messages. Follow the retention rules in `docs/security.md`.

## Tests
- Mapping tests use recorded JSON fixtures (synthetic or consented audio only).
- One live contract test, marked `@pytest.mark.live_asr`, runs only when `RUN_LIVE_ASR=1` and `DEEPGRAM_API_KEY` is set. It is not part of default CI.
