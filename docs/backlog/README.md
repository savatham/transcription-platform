# Product backlog

In build order. The details live in the GitHub issues; make changes there, not here. See them on the [project board](https://github.com/users/savatham/projects/3). An issue is built only after the owner moves its card to **Ready**.

| Issue | Title | Size | Needs |
|---|---|---|---|
| [#19](https://github.com/savatham/transcription-platform/issues/19) | Consistent errors, request IDs and safe settings | M | - |
| [#20](https://github.com/savatham/transcription-platform/issues/20) | Sign up, sign in and sign out with email and password | M | #19 |
| [#21](https://github.com/savatham/transcription-platform/issues/21) | Verify email and reset a forgotten password | M | #20 |
| [#22](https://github.com/savatham/transcription-platform/issues/22) | Sign in with Google | M | #21 |
| [#23](https://github.com/savatham/transcription-platform/issues/23) | Upload one audio or video file | M | #20 |
| [#24](https://github.com/savatham/transcription-platform/issues/24) | Upload several files at once | M | #23 |
| [#25](https://github.com/savatham/transcription-platform/issues/25) | Check duration and prepare audio in the background | M | #23 |
| [#26](https://github.com/savatham/transcription-platform/issues/26) | Transcribe a file and follow its status | M | #25 |
| [#27](https://github.com/savatham/transcription-platform/issues/27) | Transcribe with Deepgram | M | #26 |
| [#28](https://github.com/savatham/transcription-platform/issues/28) | Recover from failed transcriptions | M | #27 |
| [#29](https://github.com/savatham/transcription-platform/issues/29) | Play audio with a bouncing ball over the text | M | #26 |
| [#30](https://github.com/savatham/transcription-platform/issues/30) | Edit the transcript and keep it in time with the audio | M | #29 |
| [#31](https://github.com/savatham/transcription-platform/issues/31) | Show who is speaking | M | #27, #30 |
| [#32](https://github.com/savatham/transcription-platform/issues/32) | Download transcripts | M | #31 |
| [#33](https://github.com/savatham/transcription-platform/issues/33) | Buy transcription minutes with Stripe (test payments) | M | #20 |
| [#34](https://github.com/savatham/transcription-platform/issues/34) | Use minutes when transcribing | M | #21 |
| [#35](https://github.com/savatham/transcription-platform/issues/35) | Delete files and transcripts | S | #34 |
| [#58](https://github.com/savatham/transcription-platform/issues/58) | Add minutes with a test payment | S | #34 |
| [#59](https://github.com/savatham/transcription-platform/issues/59) | Put the app online for a demo | M | #34, #58, #56 |

## Milestones
- **Sign-in:** #19 to #22
- **Upload:** #23 to #25
- **Transcription:** #26 to #28
- **Editor and downloads:** #29 to #32
- **Payments and clean-up:** #33 to #35, #58

A first complete demo (sign in, upload, transcribe with the test engine, bouncing ball) needs only #19, #20, #23, #25, #26 and #29.

## Limits, all configurable
| Setting | Default |
|---|---|
| `MAX_UPLOAD_BYTES` | 2 GB for each file |
| `MAX_AUDIO_DURATION_SECONDS` | 7200 (2 hours) for each file |
| `MAX_FILES_PER_UPLOAD` | 20 (proposed) |
| `FREE_TRIAL_MINUTES` | 10, once per account |
| `DEEPGRAM_LANGUAGE` | `en` |
| `MEDIA_RETENTION_DAYS` | Not set: nothing is deleted automatically |

Deepgram accepts files up to 2 GB and stops requests that take more than 10 minutes to process ([limits](https://developers.deepgram.com/docs/pre-recorded-audio), checked 2026-12-23). #25 sends it a compact audio copy, so large videos stay well inside the size limit.

## Not in the backlog yet
Hosting and going live, real payments, teams and shared files, importing from a link, other languages, live transcription, account deletion.
