# ADR 0001: Technology stack

- **Status:** Proposed (confirm or change each row, then mark Accepted)
- **Date:** 2026-12-22
- **Deciders:** Product owner

## Context
An enterprise-grade transcription workflow application, developed with AI assistance (Claude Code), with separate backend and frontend, PostgreSQL-class data design, GitHub as the repository and requirements tracker, and Docker for deployment. Mainstream, well-documented, typed technologies give the AI the best results and keep the project easy to understand and maintain.

## Decision
| Area | Choice | Status |
|---|---|---|
| Backend | Python, FastAPI, Pydantic | **Chosen by owner** |
| Frontend | Next.js, TypeScript | **Chosen by owner** |
| Speech recognition | Deepgram, behind our own adapter interface | **Chosen by owner** |
| Repository, requirements, CI | GitHub, GitHub Issues, GitHub Actions | **Chosen by owner** |
| Deployment packaging | Docker | **Chosen by owner** |
| Database | PostgreSQL, SQLAlchemy (synchronous, `psycopg` 3 driver), Alembic | **Accepted by owner** (2026-12-22) |
| Typed API client | `openapi-typescript` (generates types), `openapi-fetch` (client); both pinned exactly | **Accepted by owner** (2026-12-23) |
| Background jobs | Queue inside PostgreSQL, see [ADR 0004](0004-background-jobs-and-ffmpeg.md) | **Accepted by owner** (2026-12-25) |
| Object storage | S3-compatible (SeaweedFS locally), see [ADR 0003](0003-file-storage.md) | **Accepted by owner** (2026-12-24) |
| Authentication | Our own accounts and sessions, see [ADR 0002](0002-accounts-and-sessions.md) | **Accepted by owner** (2026-12-24) |
| Backend tests | pytest, httpx2 test client | Proposed |
| End-to-end tests | Playwright | Proposed |
| Linting and types | ruff, mypy (strict); ESLint, Prettier, TypeScript strict | Proposed |
| Task runner | Root `npm run` scripts executing in Docker (works on Windows, WSL, Linux, CI) | Proposed |

## Consequences
- A single language per layer; the OpenAPI contract is the only coupling between backend and frontend.
- Everything runs in containers, so local, CI, and production behave alike.
- Each *Proposed* row must be confirmed (and the "needs ADR" ones decided in their own ADR) before a slice builds on it.
- Next.js is more than a purely internal tool strictly needs; it is kept as the UI layer only, with no business logic.
