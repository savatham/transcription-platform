# ADR 0005: Deepgram for speech to text

- **Status:** Accepted
- **Date:** 2026-12-26
- **Deciders:** Product owner

## Context
Users need the real text of their recordings, with speakers and the time of every word. Recordings can be private, and each minute costs money.

## Decision
Deepgram's `nova-3` model, in English, called from the worker behind our own interface (`backend/app/integrations/asr/`).

- **Privacy:** every request sets `mip_opt_out=true`, which keeps the recording out of the training of their models. Deepgram then keeps the data only for as long as processing takes, and says it does not store transcripts. Their documentation says that this can affect the price, without saying by how much.
- **Region:** their global address by default. `DEEPGRAM_URL` can point to a regional one, such as `https://api.eu.deepgram.com`. Deepgram asks to be contacted before production traffic moves to a regional address.
- **Waiting for the answer** in the same request, instead of a callback. It needs no public address and no second way in. Deepgram allows 10 minutes of processing.
- **No SDK:** it is one request, sent with `urllib3`, which `boto3` already brings. Their SDK changed its calls between major versions.
- **Two workers,** so that a long transcription does not hold up new uploads.

## Cost
Listed price on 2026-12-26: $0.0043 a minute, speaker labels included, so about $0.52 for 2 hours. The seconds charged for are stored with each transcription.

- A stored result is never asked for again. Wrong keys, missing credit, unusable files, and answers that take too long or have an unknown shape are not repeated automatically.
- A recording can still be sent, and perhaps charged, again: when a worker stops or is replaced while waiting (also by `npm run up`), when the connection breaks before the answer has arrived, or when the database stays away for over a minute after it. The last two are tried at most 5 times. Do not update the app while long recordings are being transcribed.

## Consequences
- The privacy policy must name Deepgram before real customers use the app.
- Limits for each user on minutes come with payments (#33). Until then, anyone with an account can use up credit.
