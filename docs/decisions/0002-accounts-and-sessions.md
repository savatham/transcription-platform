# ADR 0002: Accounts and sessions

- **Status:** Accepted
- **Date:** 2026-12-24
- **Deciders:** Product owner

## Context
Users sign in with email and password now, and with Google later. Recordings are private, so sessions must be hard to steal and must stop working at sign-out.

## Options considered
1. **Accounts and sessions in our own database**: no extra service or cost, sign-out takes effect at once. We must handle passwords carefully.
2. **Hosted sign-in service**: less code, but a monthly cost and another company holding user data.
3. **Self-contained tokens (JWT)**: no database lookup, but a signed-out token keeps working until it expires.

## Decision
Option 1.
- Passwords are hashed with scrypt from Python's standard library. Minimum 12 characters, no forced symbols.
- An account is created only after the person types in a code we sent to their email. The code is tied to the browser that asked for it, works for 15 minutes and allows 5 guesses. Sign-up codes have 6 digits; password reset codes have 8 characters, because they open existing accounts.
- Email goes out over SMTP, so any email service works. Locally it goes to a test inbox (Mailpit).
- A session is a long random token in an HTTP-only, same-site cookie. The database stores only its hash.
- The browser talks only to Next.js, which calls the API. There is one origin and no CORS.
- Sign-in attempts are limited for each email address, in the database, so the limit holds with several servers.

## Consequences
- Every signed-in request costs one indexed database lookup.
- Sign-up says when an email already has an account, which is clearer for real users. Password reset does not reveal it.
- At most 5 codes an hour go to one address, so nobody can flood an inbox. Someone who asks for 5 on purpose delays the owner's own request by up to an hour, and can repeat it.
- Someone who knows an email address can block its password sign-in for a while by guessing on purpose. Repeating both blocks can keep a signed-out owner out for as long as it goes on. Accepted until hosting is chosen: nobody gains access, people already signed in are not affected, and Google sign-in will not be blocked by it. Before launch this needs a limit for each visitor (next point).
- Attempts spread over many email addresses are not limited yet. That needs the visitor's address from a trusted proxy, so it is decided together with hosting.
- To move to a hosted service later, replace `app/modules/accounts` and keep the `users` table.
