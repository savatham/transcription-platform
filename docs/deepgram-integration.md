# Deepgram integration

Rules for AI work on this are in `.claude/skills/deepgram-asr/SKILL.md`. This page holds the reasoning.

## Design: an adapter behind our own interface
```
app/integrations/asr/
  base.py               AsrProvider interface + our result model (segments, words, speakers, confidence)
  fake.py               FakeAsrAdapter: deterministic, instant, used in tests and routine e2e
  deepgram/             the only code allowed to import the Deepgram SDK
```
Why: the vendor can change its SDK (it has, see below), its pricing, or be replaced or run alongside another engine for comparison. Only `deepgram/` changes. Everything else depends on our interface and our model.

## SDK versions differ a lot — pin and check
Observed while preparing this scaffold: the Deepgram Python SDK's calling style changed between major versions.

| SDK generation | Pre-recorded call looks like |
|---|---|
| v3 / v4 | `deepgram.listen.rest.v("1").transcribe_url(source, PrerecordedOptions(...))` (older v3 releases: `listen.prerecorded.v("1")`) |
| v5 and later | `client.listen.v1.media.transcribe_url(url=..., model="nova-3", ...)` |

A listing mirrored from PyPI showed 7.x as the latest line at the time of research (2026). Rules:
1. Pin an exact version in the lock file when the adapter is first written.
2. Write calls for **that** version, using its docs (Context7 MCP or developers.deepgram.com), not memory.
3. Upgrade deliberately in its own PR, with the live smoke test and the mapping tests.

## Request defaults (set via config, not hard-coded)
- Model: `nova-3` at the time of writing; read from `DEEPGRAM_MODEL`.
- `smart_format=true` (readable punctuation and formatting), `utterances=true`, `diarize=true` when speaker labels matter, `language` set explicitly when known.
- Auth header is `Authorization: Token <key>` (not `Bearer`).

## Long recordings: asynchronous
Use the vendor's callback option so Deepgram calls us when the result is ready, with polling or reconciliation as a safety net. The webhook endpoint:
- verifies the request is genuine (shared secret or signature supported by the chosen mechanism; check current Deepgram docs),
- is idempotent (duplicate deliveries are normal),
- only updates job state and stores the result; heavy work goes to the worker.

## Reliability
- Timeouts on all calls.
- The SDK may already retry transient errors (408, 429, 5xx) with backoff. Verify for the pinned version and do not stack a second blind retry layer on top.
- Never retry validation errors (other 4xx).
- Make submission idempotent per job.

## Cost and privacy
- Meter audio seconds per job; enforce per-user and global limits before submitting.
- Keep `ASR_PROVIDER=fake` for development and CI. Real calls happen only in the opt-in live test (`RUN_LIVE_ASR=1`).
- Before real audio is processed, confirm Deepgram's data handling (retention, region, use for model training, DPA, any feature to opt out) against your compliance requirements. Record the outcome in an ADR.
- Never log audio, transcript text, or the API key.

## Testing
| Test | Uses | Runs |
|---|---|---|
| Mapping (vendor JSON → our model) | recorded JSON fixtures from synthetic audio | every CI run |
| Job flow, review, export | `FakeAsrAdapter` | every CI run |
| Live contract smoke | real Deepgram, one tiny synthetic clip | manual or nightly, opt-in |
