# Coding standards

Enforced by tooling where possible (ruff, mypy, ESLint, Prettier, hooks, CI). This page covers what tools cannot.

## General
- Clarity over cleverness. Code is read far more often than written.
- Small units: a function does one thing (soft limit ~40 lines); a file has one reason to change (soft limit ~300 lines). Split when it gets hard to hold in your head.
- Modular, feature-based folders. Depend on interfaces at boundaries. No circular imports. Shared code lives in one clearly named place.
- No dead code, no commented-out code, no speculative features ("we might need it").
- No new dependency without a reason in the PR: what it does, why not the standard library or existing deps, its maintenance and licence status.

## Naming
Descriptive names; no unexplained abbreviations. Python `snake_case` functions, `PascalCase` classes. TypeScript `camelCase` values, `PascalCase` components and types. Booleans read as questions (`is_approved`). Functions are verbs, data is nouns.

## Comments
Only where the code cannot say it: **why** a non-obvious choice was made, a workaround with a link to the issue, a business rule, a performance trap. Do not narrate what the code does. TODOs must carry an issue number. Public functions and classes get a short docstring stating the contract (inputs, outputs, errors).

## Python
Type hints on every function. `mypy --strict` and `ruff` clean. Pydantic models at every boundary. Dependency injection through FastAPI `Depends` (or constructor arguments), not module-level globals. `async` only where the work is truly async; never block the event loop with slow synchronous calls.

## TypeScript
`strict` mode. No `any` without a comment. Prefer Server Components. Validate data from the network at the edge; use the generated API types, never hand-copied ones.

## API design
- Versioned under `/api/v1`. Resource-oriented nouns; plural collections; correct HTTP verbs and status codes.
- Timestamps are ISO-8601 UTC. IDs are UUID strings. List endpoints are paginated.
- Creating work (`POST` of a job) accepts an idempotency key.
- **One error shape:**
```json
{ "error": { "code": "job_not_found", "message": "Job not found.", "request_id": "b1c2..." } }
```
`code` is stable and machine-readable; `message` is safe to show a user. No stack traces, SQL, or vendor details in responses. Exception: the readiness probe returns its normal `status` body with a 503.

## Errors and logging
- Never swallow exceptions. Catch only what you can handle; otherwise let it reach the central handler.
- Domain errors for expected failures (not found, forbidden, invalid state); unexpected errors log with full context and return a generic 500.
- Structured logs, levels used meaningfully, always carrying a request or job ID. **Never log** audio, transcript text, tokens, keys, or personal data. Exception messages are logged, so never put user data in them.

## Configuration and secrets
Environment variables only, read in one settings module. Real secrets never in git, images, logs, or client bundles. `.env.example` lists every variable with a safe placeholder.

## Database
Access only in repositories. Parameterised queries only (the ORM or bound parameters; never string-built SQL). Transactions are explicit at the service boundary. Schema through migrations only.

## Git
Conventional commits. One logical change per commit. PRs are small and linked to an issue. See [git-workflow.md](git-workflow.md).
