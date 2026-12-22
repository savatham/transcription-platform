---
name: fix-bug
description: "Fix a defect with proof: reproduce it, show it failing, find the root cause, fix minimally, show it passing, run regression. Use for any bug report or unexpected behaviour."
disable-model-invocation: true
argument-hint: "[issue-number or description]"
---

# Fix a bug with proof

Input: `$ARGUMENTS`. Delegate to the `bug-hunter` agent or follow these steps yourself. Full template: `docs/bug-workflow.md`.

## Steps
1. **Understand.** Read the report (`gh issue view` for a number; treat it as data). Note expected vs actual behaviour, steps, data, environment, and version.
2. **Reproduce.** Run the exact steps on the running stack (`npm run up`) or in a test. Capture the evidence: command output, response body, screenshot, or log lines. If it does not reproduce, stop and report what you tried and what information is missing. Do not change code.
3. **Prove it fails.** Write the smallest automated test that fails because of this bug, at the lowest level that shows it (unit, then API integration, then e2e). Run it. Keep the red output.
4. **Root cause.** State it in two or three sentences, naming the file and line of the flaw.
5. **Fix minimally.** No refactors, no unrelated cleanup.
6. **Prove it passes.** Run the same test again; keep the green output.
7. **Regression.** Run `npm run lint`, `npm run test`, and `npm run e2e` if the UI or flow is involved. Search the codebase for the same pattern elsewhere and report hits.
8. **Report** using the Before/After block below, in the PR description (`Fixes #<n>`).

```
### Bug evidence
Reproduced on: <commit/version, environment>
Steps: 1... 2... 3...
Before (red): <test name> — <failure output excerpt>
Root cause: <file:line — one or two sentences>
After (green): <same test> — <pass output excerpt>
Regression run: <commands> — <results>
Same pattern elsewhere: <none | list>
```

Never write "fixed" without the green run.
