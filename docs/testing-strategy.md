# Testing strategy: test like a human, only what is needed

## Principles
1. **Test what a user (or the next system) depends on**, not how the code is written. If a refactor that keeps behaviour breaks a test, the test was wrong.
2. **Risk decides what gets a test**, not a coverage number. We set no percentage target. Every test must justify the failure it would catch.
3. **Prove, don't claim.** A change is verified only by real runs with captured output.
4. **Few, stable, meaningful tests** beat many brittle ones. A flaky test is fixed or deleted, never retried until it passes.
5. **Mock the outside world, not your own code.** The fake ASR adapter stands in for Deepgram; the database, API, and UI are real.

## Levels
| Level | Purpose | Tool | Volume |
|---|---|---|---|
| Unit | Non-trivial logic: state machine, mapping, validation, calculations | pytest | Only where logic is non-trivial |
| API integration | Each endpoint against a real database; one happy path plus each meaningful failure | pytest + test client + Postgres | One or two per endpoint |
| Human-style journeys | Full flows as a person performs them, in a real browser | Playwright (`e2e/`) | A handful of critical journeys |
| Live vendor smoke | Real Deepgram contract still holds | pytest `live_asr` marker | One test, opt-in |
| Exploratory (by `qa-tester`) | Finds what scripts do not | Playwright MCP, a real browser | Each slice, before the PR |

## Deciding whether to write a test
Ask in order: Does a user or another system depend on this behaviour? Would a bug here be costly (data loss, wrong transcript, security, money)? Is it already covered by a higher-level test? Only write the test if the first two are yes and the third is no. Skip tests for trivial getters, framework behaviour, and pass-through code.

## Critical journeys for this product (candidates for `e2e/`)
1. Sign in, upload a valid audio file, see the job progress to "ready for review".
2. Open a transcript, play audio, correct text and a speaker label, save, reload and see the change persisted.
3. Approve a transcript and export it; the file is correct.
4. Upload an unsupported or corrupt file: clear error, no orphan job.
5. A transcription that fails: the user sees a helpful state and can retry.
6. Permissions: one user cannot open another user's transcript.
Add journeys only through `/human-test`, and only when stable and high-value.

## Rules for browser tests
Locate by role, label, text. Web-first assertions that auto-wait; no fixed sleeps. Independent tests that create and clean up their own data. No order dependence. One journey per test, named as the outcome.

## Data
Synthetic or consented audio only, small, with expected results beside each file (`e2e/fixtures/`). Seed data via API or scripts, never by hand. A fresh, disposable database per run.

## Evidence format
Every verification records: what was tested, commit, steps, expected vs actual, and proof (output excerpt or screenshot). It goes in the PR.

## CI gates
Lint, types, unit and integration tests, e2e, secret scan, and the migration-immutability check must all pass before merge. Live vendor tests are excluded from default CI.
