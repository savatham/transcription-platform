# ADR 0009: Minutes for transcribing

- **Status:** Accepted
- **Date:** 2026-12-30
- **Deciders:** Product owner

## Context
Transcribing costs us money for every minute of sound. Users get some minutes free and pay for more. People who try the demo must be able to go through all of this without real money, and must not be able to run up a bill.

## Decision
- **One table of entries** (`minutes_entries`) for everything that is added or used. A balance is the sum of the entries. There is no second number that could disagree with them.
- **Every account gets 10 free minutes once** (`FREE_TRIAL_MINUTES`). They are given on first use and not at sign-up, so that accounts from before have them too. The database allows only one such entry for each account.
- **Minutes are taken when a transcription starts,** in the same transaction, one request of a user after the other. Starting twice, or many files at once, cannot take them twice or go below zero.
- **They are returned if there is no transcript:** after a final failure, or if the file is deleted before a worker has begun. If it is deleted later, the sound may have been sent already, and the minutes stay used.
- **A recording is rounded up to full minutes.** Parts of a second do not count, because a file of ten minutes often measures a little more.
- **The whole site has a daily limit** (`DAILY_TRANSCRIPTION_MINUTES`, 300), which counts all users together. Minutes that were returned count too, because a failed attempt may have cost us money all the same.
- **A test payment stands in for a real one.** It is off unless `TEST_PAYMENTS=true`, says that no real money is involved, and never accepts card details: the payment page offers two sample cards, one of which is declined, and their details cannot be changed. The prices are examples. One account can add 120 minutes a day (`DAILY_TEST_MINUTES`). The browser chooses its ID and keeps it in the tab until the payment has worked, so sending it twice adds the minutes once.

## Consequences
- Real payments ([#33](https://github.com/savatham/transcription-platform/issues/33)) add another kind of entry. Test payments must then be switched off.
- Days begin at midnight UTC, which is early morning in India.
- One visitor can use up what the whole site has for a day. That is accepted for a demo.
- Somebody can get free minutes again with another email address.
