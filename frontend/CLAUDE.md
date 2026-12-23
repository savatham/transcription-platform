# Frontend rules (Next.js + TypeScript)

Read the root `CLAUDE.md` first. These rules add to it for work inside `frontend/`.

## Required npm scripts (CI depends on these exact names)
`dev`, `build`, `start`, `lint` (ESLint and Prettier), `typecheck`, `test` (add `test` once there is something worth unit-testing).

## Principles
- The frontend is the UI layer. No business rules, no database access, no vendor SDKs (Deepgram is never called from the browser).
- It talks to the backend only through a typed client: `getApiClient()` in `src/lib/api/client.ts` (server code only). Its types are generated from `contract/openapi.json` by `npm run api:generate` (repo root); never edit `src/lib/api/schema.d.ts` by hand. Never hand-write request types that duplicate the contract. If an endpoint is missing, stop and ask for it.
- TypeScript `strict`. No `any` without a comment explaining why.
- Server Components by default. Add `"use client"` only where interactivity needs it.
- Keep server state in a data-fetching layer, not scattered `useEffect` calls. Keep components small; one responsibility each.
- Design every state: loading, empty, error, success, and long-running (a transcription in progress, with progress or status).
- Accessibility is part of done: semantic elements, labels on inputs, keyboard operation, visible focus, readable contrast. Audio players need captions or the transcript alongside.
- Secrets never reach the client. Only non-secret values may use `NEXT_PUBLIC_`.
- Use roles, labels and text so tests can find elements the way a person would. Avoid test-only IDs unless there is no accessible alternative.

## Testing
Human-style journeys live in `e2e/`. Add unit tests only for non-trivial client-side logic. See `docs/testing-strategy.md`.
