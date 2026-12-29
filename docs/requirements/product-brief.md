# Product brief

> **Draft from the product owner's request of 2026-12-23.** Items marked *(assumed)* were not stated by the owner and need confirmation. The AI should not treat them as decided.

## 1. Purpose
Users upload audio or video, get a transcript, correct it in a built-in editor, and download it. They pay for transcription with prepaid minutes.

**Reference application** (named by the owner): [TurboScribe](https://turboscribe.ai/). Use it for the general flow and feature ideas. Do not copy its name, branding, text or page design. Its site blocks automated reading, so the AI knows it only from search results (2026-12-23): upload, transcribe, check in a web editor, export. Three free files a day of up to 30 minutes, then a flat-price "unlimited" plan. Exports to DOCX, PDF, TXT, SRT and VTT. Labels speakers.

## 2. Users and roles
- Anyone can sign up with Google, or with an email address and password.
- One kind of user, who sees only their own files. No teams or administrators in the first release *(assumed)*.

## 3. Audio and transcription
- Audio and video files, several at a time.
- Limits, all configurable: 2 GB for each file; 2 hours of audio for each file.
- English recordings. The backend sends the audio to Deepgram.
- The transcript shows who is speaking, and speakers can be renamed.
- Uploaded files only, no live transcription *(assumed)*.

## 4. Editor
- Built in. A ball bounces from word to word in time with the audio, and stays in time after edits.
- Videos play as sound only *(assumed)*.
- The user corrects their own transcript; no separate reviewer or approval step *(assumed)*. `docs/job-workflow-states.md` still describes one and must be updated when [#26](https://github.com/savatham/transcription-platform/issues/26) is planned.

## 5. Output
- Download the transcript as TXT, DOCX, PDF, SRT or VTT. The original file is not downloadable *(assumed)*.

## 6. Integrations
- Google sign-in, Deepgram, and Stripe. Test payments only for now.

## 7. Non-functional
- Not stated yet: expected volume, how long files are kept, data region, compliance rules, supported browsers, hosting.

## 8. Out of scope for the first release
See "Not in the backlog yet" in [the backlog](../backlog/README.md).

## 9. Decided on 2026-12-23
English only. Prepaid minutes, with 10 free minutes once per account (30 until the owner changed it on 2026-12-29). Speaker labels included. Importing from a link comes later. The 2-hour limit is for each file. Files are private to each user.

## 10. Open questions
1. Minute packages, prices and currency (needed for [#33](https://github.com/savatham/transcription-platform/issues/33)).
2. How long files are kept (needed for [#35](https://github.com/savatham/transcription-platform/issues/35)).
3. Whether Deepgram's data handling is acceptable for customer recordings (needed for [#27](https://github.com/savatham/transcription-platform/issues/27)).
4. Expected volume, data region, compliance rules, supported browsers and hosting (needed before going live).
