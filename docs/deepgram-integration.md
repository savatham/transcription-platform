# Deepgram integration

Rules for AI work on this are in `.claude/skills/deepgram-asr/SKILL.md`. This page holds the reasoning. The decisions are in [ADR 0005](decisions/0005-deepgram.md).

## Design: an adapter behind our own interface
```
app/integrations/asr/
  base.py       what the app expects of an engine, and our result model (segments, speakers, words)
  fake.py       free, makes up the text; used in tests, browser tests and development
  deepgram.py   the only code that knows Deepgram
  factory.py    chooses one by ASR_PROVIDER
```
Why: the vendor can change its interface or its prices, or be replaced. Everything else depends on our own model.

## The request
One `POST /v1/listen` with the prepared audio copy, sent by the worker, which waits for the answer. The options are in `deepgram.py`; model, language and address are settings. `mip_opt_out=true` must stay.

- Temporary problems (429, 408, 422, 5xx, a broken connection) are repeated by the job queue, not by the adapter.
- A wrong key, no credit, an unusable file, more than 10 minutes of processing, and an answer of unknown shape are final, because repeating them costs money or cannot help. The user can still press Try again.
- Check the current documentation for changes (Context7 or developers.deepgram.com), not memory.

## Cost and privacy
- Meter audio seconds per job; enforce per-user and global limits before submitting.
- Keep `ASR_PROVIDER=fake` for development and CI. Real calls happen only in the opt-in live test (`RUN_LIVE_ASR=1`).
- Before real audio is processed, confirm Deepgram's data handling (retention, region, use for model training, DPA, any feature to opt out) against your compliance requirements. Record the outcome in an ADR.
- Never log audio, transcript text, or the API key.

## Testing
| Test | Uses | Runs |
|---|---|---|
| Request, answer and failures | a local server that gives the documented answers | every CI run |
| Job flow, review, export | `FakeAsrEngine` | every CI run |
| Live contract smoke | real Deepgram, one tiny synthetic clip | manual or nightly, opt-in |
