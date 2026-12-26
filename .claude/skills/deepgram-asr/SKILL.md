---
name: deepgram-asr
description: "Rules for speech-to-text with Deepgram: the engine interface, the single request, response mapping, what may be repeated, cost and privacy limits, and test doubles. Use for any task touching transcription code."
---

# Deepgram integration rules

Decisions: `docs/decisions/0005-deepgram.md`. Reasoning: `docs/deepgram-integration.md`.

## Before writing any code
Look up the current Deepgram documentation (Context7 or developers.deepgram.com). Do not write parameters from memory: they change, for example `diarize_model` replaced `diarize`, and sending both is refused.

## Boundary
- All Deepgram code lives in `backend/app/integrations/asr/deepgram.py`. The rest of the app depends only on `base.py` in the same folder.
- No SDK. It is one request, sent with `urllib3`. The worker sends the prepared audio copy and waits for the answer. No callback, so no public address is needed.
- Turn the answer into our own segments and timed words at once. Do not store or log the raw answer.
- `FakeAsrEngine` is free and is used for tests, browser tests and development.

## Request
- `DEEPGRAM_MODEL`, `DEEPGRAM_LANGUAGE` and `DEEPGRAM_URL` are settings. The other options are in the adapter.
- `mip_opt_out=true` must always be sent. It keeps recordings out of the training of their models.
- The header is `Authorization: Token <key>`, not `Bearer`.

## What may be repeated
Every repeat can cost money. The job queue repeats, never the adapter.
- **Temporary, repeated:** 408, 422 (interrupted upload), 429, 500, 502, 503, a broken connection.
- **Final:** 400, 401, 402, 403, 504 (over 10 minutes of processing), no answer in time, an answer of unknown shape. The user can press Try again.
- A stored result is never asked for again.
- Store the seconds that Deepgram charged for with each transcription.
- Failures end as `failed` with a reason that is safe to show, never as a hang.

## Privacy
Never log audio, transcripts or keys, and never put them in error messages. Follow the retention rules in `docs/security.md`.

## Tests
- Unit tests use a local server that gives Deepgram's documented answers. They never contact the real one.
- One live test, marked `live_asr`, runs only with `RUN_LIVE_ASR=1` and a key. It costs money, so run it by hand and only with the owner's consent. It is not part of CI.
