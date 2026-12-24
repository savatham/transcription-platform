# Transcription Workflow Platform

Upload audio → Deepgram transcribes → humans review and correct → approved transcripts are exported.
FastAPI backend · Next.js frontend · PostgreSQL · Docker · GitHub Issues + Actions · built with Claude Code.

> **Status: scaffold.** This repository contains the working agreements, AI configuration, CI, and a minimal runnable backend and frontend. Product features are built slice by slice from GitHub Issues.

## Quick start
Prerequisites and Windows setup: **[docs/environment-setup.md](docs/environment-setup.md)** (read this first on Windows).

```bash
cp .env.example .env        # Windows PowerShell: Copy-Item .env.example .env
npm run up                  # build and start the stack in Docker
# App: http://127.0.0.1:3000 · API docs: http://127.0.0.1:8000/api/docs
npm run lint && npm run test
npm run e2e:setup && npm run e2e   # human-style tests (one-time browser install)
npm run down
```
Then start Claude Code in this folder: `claude`.

## How work flows
1. A requirement is written as a GitHub Issue (small slice, acceptance criteria). A human moves its card to **Ready** on the project board.
2. `/new-feature <issue>`: plan → **human approves** → build → test → independent review → PR.
3. Bugs go through `/fix-bug`: reproduce, prove failing, fix, prove passing, regression.
4. A human merges. Repeat with the next slice.

Details: [docs/ai-dev-workflow.md](docs/ai-dev-workflow.md) · [docs/README.md](docs/README.md) for the full index.

## What is where
| | |
|---|---|
| `CLAUDE.md`, `backend/CLAUDE.md`, `frontend/CLAUDE.md` | Rules Claude follows every session |
| `.claude/` | Agents, skills, hooks, permissions |
| `.mcp.json` | MCP servers (GitHub, Playwright, Context7) |
| `docs/` | Architecture, standards, testing, security, decisions |
| `.github/` | Issue and PR templates, CI, Dependabot |
