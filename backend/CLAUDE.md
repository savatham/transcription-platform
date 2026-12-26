# Backend rules (FastAPI)

Read the root `CLAUDE.md` first. These rules add to it for work inside `backend/`.

## Layout (feature modules, not type folders)
```
app/
  main.py              app factory only
  core/                config, logging, error handling, security helpers
  api/v1/router.py     mounts each module's router under /api/v1
  modules/<feature>/   router.py · service.py · repository.py · schemas.py · models.py
  integrations/        one folder per outside system; asr/ holds the interface + adapters
  db/                  engine, session, base model
  workers/             background job entry points
migrations/            Alembic
tests/unit · tests/integration
```
A module may import `core`, `db`, and `integrations` interfaces. Modules do not import each other's internals; they call each other's `service` functions or use events. No circular imports.

## Layers
- `router` parses and returns schemas. No business rules, no SQL.
- `service` holds rules and orchestration. No HTTP types, no vendor SDKs.
- `repository` is the only place that talks to the database.
- Vendors (Deepgram, object storage) only through interfaces in `app/integrations/`. Adapters map vendor types to our domain model.

## Conventions
- Python 3.11+, full type hints, `mypy --strict` clean, `ruff` clean (`npm run lint`).
- Pydantic models for every request and response. Never return ORM objects directly.
- One error shape for the whole API (see `docs/coding-standards.md`). Raise domain exceptions; one handler maps them.
- Settings only via `app/core/config.py`. No `os.environ` elsewhere.
- Blocking work (transcription, exports) runs as a job, never inside a request. Exception: downloading one transcript, which takes about a second and is limited to two at a time.
- Logs: structured, with a request or job ID. Never log audio, transcripts, tokens, or API keys.
- Dependencies: ask before adding one. Record why in the PR. After editing `pyproject.toml`, run `uv lock` and commit `uv.lock`; the Docker build fails if they disagree.

## Testing
- `tests/unit` for non-trivial pure logic. `tests/integration` for API-level behaviour against a real database.
- Default to `ASR_PROVIDER=fake`. Tests marked `live_asr` call the real vendor and are opt-in.
- Run with `npm run test` from the repo root (Docker), or `uv run pytest` inside `backend/`.
