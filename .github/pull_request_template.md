## What and why
<!-- One or two sentences. Link the issue: Closes #<n> (or Fixes #<n> for a bug). -->

## Changes
<!-- Bullet list of the meaningful changes, grouped backend / frontend / data / infra. -->

## Evidence
<!-- Real output, not claims. Delete sections that do not apply. -->
- **Lint and tests:** `npm run lint` / `npm run test` — <result>
- **Human-style verification (`/human-test`):** <verdict per acceptance criterion, link or paste screenshots>
- **Bug fixes only — before/after:**
  - Reproduced on: <commit/environment>
  - Before (red): <failing test output>
  - After (green): <same test passing>
  - Regression run: <commands and results>
- **Migrations:** up and down output; locking or data-loss risk: <none | describe>

## Checklist
- [ ] Meets `docs/definition-of-done.md`
- [ ] API contract updated first (if changed), client regenerated
- [ ] No secrets, audio, or transcripts in code, logs, fixtures, or screenshots
- [ ] Docs / ADR updated where behaviour or decisions changed
- [ ] Independent review done (`/review-pr`) and Blockers resolved
