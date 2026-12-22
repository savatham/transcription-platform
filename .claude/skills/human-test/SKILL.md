---
name: human-test
description: "Functional testing the way a human tester does it: derive a charter from acceptance criteria, explore the running app in a real browser, record evidence, then codify only the valuable journeys as Playwright tests. Use to verify a slice or before opening a PR."
---

# Human-style functional testing

The goal is confidence that a person can do the job, with the smallest suite that gives it. More tests are not better tests.

## 1. Charter (before touching the app)
From the acceptance criteria write 5–10 lines: the user, the goal, the happy path, and the 2–3 risks worth testing. For this product, typical risks are: unsupported or corrupt audio, very large or very long files, a transcription that fails or takes long, leaving the page mid-job, two reviewers editing one transcript, expired sessions, and cost-driving repeats.

## 2. Explore (a person, not a script)
- Start the stack: `npm run up`. Use the fake ASR adapter unless the charter needs the real service.
- Drive the app with the Playwright MCP tools: navigate, click, type, wait, refresh, go back. Prefer what a user sees (roles, labels, text).
- At each step look for: console errors, failed or slow network requests, wrong or missing states (loading, empty, error), confusing wording, broken keyboard navigation.
- Take a screenshot at every verdict point.

## 3. Verdicts and evidence
For each acceptance criterion: **Pass / Fail / Blocked**, with steps, expected vs actual, evidence (screenshot, log excerpt), and the commit tested. A failure becomes a bug report with exact reproduction steps. Fixing it is `/fix-bug`.

## 4. Codify selectively
Write a Playwright spec in `e2e/tests/` **only** when the journey is stable, high-value, and cheap to keep. Rules:
- One user journey per test; name it as the outcome ("reviewer corrects a transcript and approves it").
- Locators by role, label, or text. No CSS chains, no fixed sleeps. Use web-first assertions that auto-wait.
- Each test creates its own data and cleans up; tests do not depend on order.
- Prove outcomes through the UI and the API, not by peeking at internals.
- Mock nothing inside the app. Replace only the outside world: the fake ASR adapter stands in for Deepgram.
- If a test is flaky, fix or delete it. Never add retries to hide it.

## 5. Report
Charter, verdict table, defects with reproduction steps, specs added, and what was deliberately not tested and why.
