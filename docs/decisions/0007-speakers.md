# ADR 0007: Speakers

- **Status:** Accepted
- **Date:** 2026-12-28
- **Deciders:** Product owner

## Context
The engine tells speakers apart but does not know their names. Users want to see who said what, also in downloads.

## Decision
- **Names belong to the transcript,** by speaker number, in one column (`speaker_names` on `transcriptions`). Paragraphs keep only the number, so a new name appears everywhere at once and the words and their times are never touched.
- **One version number for all speakers,** separate from those of the paragraphs. Naming a speaker therefore never clashes with typing. If two tabs name different speakers, both names stay. If they name the same one, the first stays and the other tab is told.
- **No two speakers with the same name.** Nobody could tell them apart in a download.
- **A single speaker without a name is not shown.** Transcripts made before this feature follow the same rules.
- **Restoring the original** also removes the names.
- **A paragraph can be given to another speaker,** also to someone new ([ADR 0008](0008-whole-text-editor.md)). The next free number is chosen by the browser.

## Consequences
- Names are personal data. They are deleted with the transcript and must never be logged.
- The same person has to be named again in every recording.
