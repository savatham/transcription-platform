# Definition of Done

A slice is done only when every applicable item is true **and evidenced in the PR**.

During the setup phase there are no PRs; see [git-workflow.md](git-workflow.md) for what replaces the PR items.

- [ ] Acceptance criteria from the issue each have a verdict (pass) from a real run (`/human-test`).
- [ ] The slice works end to end through every layer it touches (UI, API, data), not just in isolation.
- [ ] `npm run lint` and `npm run test` pass; `npm run e2e` passes when a flow or UI changed.
- [ ] Only justified tests added (see testing strategy); no tests weakened or removed to pass.
- [ ] API contract updated first and client regenerated, if the API changed.
- [ ] Migration reversible, tested up and down, reviewed, if the data model changed.
- [ ] No secrets, audio, transcript text, or personal data in code, logs, fixtures, or screenshots.
- [ ] Failure paths designed: errors, empty states, and long-running states are handled and visible to the user.
- [ ] Accessibility checked for any UI change (keyboard, labels, focus, contrast).
- [ ] Code follows `docs/coding-standards.md`; comments only where they add why.
- [ ] Independent review (`code-reviewer`) done and all Blockers resolved.
- [ ] Docs, ADR, and `.env.example` updated where behaviour, decisions, or configuration changed.
- [ ] CI is green on the PR.
- [ ] A human has reviewed and merged.

For a **bug fix**, also: reproduced, red test shown, root cause stated, green test shown, regression run, same-pattern search done.
