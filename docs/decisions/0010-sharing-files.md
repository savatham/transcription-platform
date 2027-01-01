# ADR 0010: Sharing files with other users

- **Status:** Accepted
- **Date:** 2026-12-31
- **Deciders:** Product owner

## Context
The person who checks a transcript is not always the one who uploaded it. Recordings are sensitive, so access must be narrow, easy to take away, and impossible to forget in a new route.

## Decision
- **Two roles besides the owner.** A viewer listens and reads. An editor also corrects the text and speakers, and downloads the transcript. Everything else is only for the owner: the original recording (also the picture of a video), restoring the original text, transcribing, renaming, deleting and sharing.
- **One place decides** (`media/access.py`), as a condition inside the database query. Every query for a user names the access it needs. A test tries every route about a file as owner, editor, viewer, former editor and stranger, and fails if a new route is missing from it.
- **To somebody without access, a file does not exist** (404). Somebody who may see it, but not do this, is told so (403).
- **A share belongs to an email address.** If it has no account, it is stored and listed all the same, so sharing does not tell who has one (signing up still does, see [ADR 0002](0002-accounts-and-sessions.md)). It gives no access, also not to an account made later: an address could belong to somebody else by then. The owner can share again or change the role, and then that account gets access. The history does not mention it, because that would tell.
- **An end date is checked in every query,** so access ends by itself.
- **One account can invite 20 times an hour** (`INVITATIONS_PER_HOUR`), and change existing shares 200 times. Taking access away always works.
- **Guests do not see the original file name or number.** The title starts as the file name, so the share window shows which name people will see.
- **Every change of access is recorded** in `file_events`, and so is who corrected the text, named speakers or restored the original. The browser saves every few seconds, so each person is listed at most once an hour for the text and once for the speakers, and again after a restore or a change of access. What exactly was changed is not kept. Only the owner sees the history, and it goes together with the file.
- **Links to a recording work for 10 minutes.** When a link has expired and the browser needs more of the recording, the player asks for a new one and goes on at the same place. Without access it gets none.

## Consequences
- The owner's address is shown to those they share with, and an editor's work shows that they have an account.
- No emails are sent. The owner has to tell people.
- Links to a recording still work for up to 10 minutes after access ends, also after signing out. What the browser has already loaded can be played and read for as long as the page stays open.
- A correction that is being saved at the very moment access is taken away can still be stored. Those that are waiting, and every later request, are refused.
- **A text has an upper limit** (5,000 paragraphs, 50 speakers, 500,000 characters, and 5 MB with the times of its words: about three times what two hours of speech need). Otherwise an editor could make it too large for its owner to open.
- Whoever can play a recording can also keep it. Roles make that harder but cannot prevent it.
