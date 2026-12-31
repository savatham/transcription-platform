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
- **A share belongs to an email address.** If it has no account, it is stored and listed all the same, so nobody can find out who has one. It gives no access, also not to an account made later: an address could belong to somebody else by then. The owner can share again, and that is not recorded, because the history would tell.
- **An end date is checked in every query,** so access ends by itself.
- **One account can invite 20 times an hour** (`INVITATIONS_PER_HOUR`), and change existing shares 200 times. Taking access away always works.
- **Guests do not see the original file name or number.** The title starts as the file name, so the share window must show which name people will see.
- **Every change is recorded** in `file_events`, which goes together with the file.

## Consequences
- The owner's address is shown to those they share with, and an editor's work shows that they have an account.
- No emails are sent. The owner has to tell people.
- Links to a recording still work for up to four hours after access ends. Shorter ones, which the player renews, follow with the next part of [#56](https://github.com/savatham/transcription-platform/issues/56).
- A correction that is being saved at the very moment access is taken away can still be stored. The next request is refused.
- Whoever can play a recording can also keep it. Roles make that harder but cannot prevent it.
