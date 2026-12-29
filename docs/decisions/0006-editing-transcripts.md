# ADR 0006: Editing transcripts

- **Status:** Replaced by [ADR 0008](0008-whole-text-editor.md)
- **Date:** 2026-12-28
- **Deciders:** Product owner

## Context
Users correct what the engine misheard. Afterwards the words must still match the sound, nothing typed may get lost, and the original must stay available. A 2-hour recording has about 18,000 words.

## Decision
- **One paragraph at a time,** in a normal text box, saved by itself after a second without typing. One editable page with every word would be slow and fragile, above all on phones.
- **Corrections are stored beside the original** (`edited_text` and `edited_words` on `segments`). Restoring removes them.
- **Word times are always worked out from the original** by the API (`timing.py`). Unchanged words keep their times, also with other capitals or punctuation. A replaced word takes the time of the old one, and added words share the pause they stand in. The same text always gets the same times, so undo needs no stored times and many small changes cannot add up to an error.
- **A version number on every paragraph.** A save based on an older version is refused, and the user chooses between the two texts. Different paragraphs can be edited in two tabs.
- **Undo is kept in the browser tab,** for as long as the page is open.

## Consequences
- Words added where there is no pause overlap the end of the word before. The ball is only roughly right on them.
- Texts that are not saved yet live only in the open tab. Keeping them in the browser's storage would leave private text on shared computers. The browser asks before the tab is closed.
- Paragraphs cannot be split or joined yet. That fits better with changing speakers (#31).
