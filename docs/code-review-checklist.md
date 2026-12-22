# Code review checklist

Used by the `code-reviewer` agent and by humans. Severity: **Blocker** (must fix), **Should fix**, **Nit**.

## Correctness
- Does it satisfy every acceptance criterion in the issue, and nothing more?
- Edge cases: empty input, huge input, concurrent access, retries, duplicates, time zones, partial failure.
- Job state changes go through the state machine only.

## Security (OWASP Top 10 mindset)
- Every route authenticated unless explicitly public; **object-level authorisation** checked (can *this* user see *this* transcript?).
- All input validated at the edge. Uploads: type, size, content sniffing, safe filenames, no path traversal.
- No SQL string building. No secrets in code, logs, images, or client bundles.
- Webhooks verified and idempotent. CORS and cookies configured deliberately.
- No audio, transcript text, tokens, or personal data in logs or error messages.

## Contract and data
- API change updated the OpenAPI contract first; client regenerated; backward compatible or versioned.
- Migration is reversible, safe on a populated table, one logical change, with up/down output in the PR. No edits to merged migrations.
- New data has a retention and deletion rule.

## Tests and evidence
- Tests exercise the acceptance criteria, not the implementation. No weakened or deleted tests without a stated reason.
- Real run output present (lint, tests, human-test verdicts). Bug fixes carry the red/green evidence block.

## Design and maintainability
- Layering respected; vendors behind interfaces; no circular imports.
- Names clear; functions small; no dead or commented-out code; comments explain why.
- No unnecessary dependency; any new one justified.

## Operations
- Timeouts, bounded retries, and clear failure states on external calls.
- Config via environment; `.env.example` updated; Docker and CI still pass.
- Logging is useful and safe.

## Common AI-generated-code problems to look for
- **Invented APIs or packages**, or calls written for an older or newer SDK version than the one pinned (especially Deepgram).
- Over-engineering: abstractions, options, and layers nobody asked for.
- Tests that assert what the code does instead of what it should do; mocks that hide the real behaviour.
- Swallowed exceptions, broad `except`, silent fallbacks that hide failures.
- Duplicated logic instead of reuse; large unfocused files.
- Quietly changed unrelated code, formatting churn, or removed checks to make something pass.
- Confident claims in the PR description that no output supports.
