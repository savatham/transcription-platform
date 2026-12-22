# Lessons learned

One line per lesson, newest first. When the same lesson appears twice, promote it to `CLAUDE.md`, a skill, a hook, or a CI check (enforcement beats prose).

Format: `YYYY-MM-DD · what went wrong or was learned · what to do instead`

- 2026-12-22 · Deepgram's Python SDK changed its calling style across major versions; code from memory or old tutorials breaks · pin the version, read the docs for that version (Context7), keep all SDK calls inside `integrations/asr/deepgram/`.
- 2026-12-22 · Starlette's `TestClient` now warns that `httpx` is deprecated for it and asks for `httpx2` · the dev dependency is `httpx2`; check warnings in test output instead of ignoring them.
- 2026-12-22 · Windows checkouts can convert line endings to CRLF, which breaks shell scripts and Docker builds on Linux · `.gitattributes` forces LF; keep it.
- 2026-12-22 · `make` is not available on a default Windows setup · task entry points are root `npm run` scripts that run in Docker.
