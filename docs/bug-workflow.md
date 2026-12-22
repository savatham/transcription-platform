# Bug workflow: reproduce, prove, fix, prove

A bug is not fixed until you have shown it failing and then shown it passing.

## Steps
1. **Report.** Use the Bug issue template: steps, expected, actual, version, evidence. Remove personal data and audio content from evidence.
2. **Reproduce.** On the running stack (`npm run up`) or in a test, following the exact steps. Capture evidence. **If it cannot be reproduced, stop**: record what was tried, ask for more information, and change no code.
3. **Prove it fails.** Write the smallest automated test that fails *because of this bug*, at the lowest level that shows it (unit → API integration → e2e). Run it and keep the red output.
4. **Root cause.** Two or three sentences naming the flaw and where it is. Symptom patches are rejected in review.
5. **Fix minimally.** Smallest change that removes the cause. No unrelated refactors.
6. **Prove it passes.** The same test, now green. Keep the output.
7. **Regression.** Run the full suite (`npm run lint`, `npm run test`, `npm run e2e` if flow or UI is involved). Search the codebase for the same pattern.
8. **Close.** PR uses `Fixes #<n>` and the evidence block below. If an AI mistake caused it, add a lesson to [lessons-learned.md](lessons-learned.md).

## Evidence block (paste into the PR)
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

## Severity guide
| Severity | Examples | Response |
|---|---|---|
| Blocker | Data loss, security hole, wrong transcript saved silently, nothing works | Stop other work |
| Major | Key flow broken, no workaround | Next slice |
| Minor | Workaround exists | Scheduled |
| Cosmetic | Wording, spacing | Batch |
