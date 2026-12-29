# ADR 0008: One editor for the whole text

- **Status:** Accepted (replaces [ADR 0006](0006-editing-transcripts.md))
- **Date:** 2026-12-29
- **Deciders:** Product owner

## Context
Correcting one paragraph at a time was too limited. People expect a page to type in, as in a word processor: select across paragraphs, split and join them, and replace a word everywhere. The words must still match the sound, nothing typed may get lost, and the original must stay available. ADR 0006 rejected one editable page as too slow, so a trial with 18,000 words came first. It was fast enough.

## Decision
- **Tiptap** (built on ProseMirror, MIT licence, used without its paid services) is the editor. Building one ourselves would mean solving selection, undo, pasting and typing on phones again.
- **Word times travel with the words** in the editor, as bold would. Words that are typed have none until they are saved: the API gives them the pause they stand in, or a part of the word before. Copied words get new times and moved words keep theirs, so no moment has two words.
- **Corrected paragraphs have a table of their own** (`paragraphs`), with times, speaker, order and who changed them last. The first correction copies all paragraphs into it. What the engine heard (`segments`) never changes, and restoring deletes the copy.
- **One request saves changed, added and removed paragraphs, all or nothing.** It can be repeated safely when an answer gets lost. The browser chooses the IDs of new paragraphs for this reason.
- **Each paragraph has a version,** taken from one counter for the transcript. A save based on an older version is refused. The browser then joins both texts, and asks the user only about passages that both have changed.
- **Removed paragraphs stay as hidden rows,** so that undo can bring them back and another tab cannot revive them by accident.
- **Undo is kept in the browser tab** and covers text, speakers and names in one order. It never removes what came from another tab.
- **Pasting brings in plain text only.**

## Consequences
- The times of typed words are estimates.
- Texts that are not saved yet live only in the open tab. Keeping them in the browser's storage would leave private text on shared computers. The browser asks before the tab is closed.
- Two people cannot type in the same paragraph at the same moment. That would need a server for live editing, which was decided against for now.
- A change of more than about 5,000 words is saved in several requests, and whatever takes words away goes last. If the connection breaks in between, the rest follows later.
- When this version is installed, the old backend has to stop before the migration runs: corrections that it saves afterwards would not be seen.
- The old columns `edited_text`, `edited_words` and `version` on `segments` are no longer read. They can be removed once the new table has proven itself.
