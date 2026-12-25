# Environment setup

Everything runs in Docker through root `npm run` scripts, so the same commands work on Windows, WSL, macOS, Linux, and CI. You need Node only to run those scripts, the e2e tests, and the Claude Code hooks.

## Prerequisites
| Tool | Why |
|---|---|
| Docker Desktop (Windows/macOS) or Docker Engine (Linux) | Runs the stack, tests, and linters |
| Git | Version control |
| Node.js 24 LTS | Root scripts, Playwright, Claude Code hooks |
| GitHub CLI (`gh`) | Issues, PRs, CI status; run `gh auth login` once |
| Claude Code | The AI developer |
| uv 0.14.0 (only when changing Python dependencies) | Run `uv lock` in `backend/` after editing `pyproject.toml`. Use the version pinned in `backend/Dockerfile` |

## Windows: choose one setup

### Option A — WSL 2 (recommended)
Best Docker performance and the closest match to CI and production (Linux).
1. In PowerShell: `wsl --install` (reboot if asked), then open the Ubuntu app.
2. In Docker Desktop: Settings → Resources → WSL integration → enable your Ubuntu distro. (Docker Desktop must use the WSL 2 backend.)
3. Inside Ubuntu, install Git, Node 24 (for example via `nvm`), `gh`, and Claude Code.
4. **Clone the repository inside the Linux filesystem** (for example `~/projects/transcription-platform`), **not** under `/mnt/c/...`. Bind mounts from the Windows drive are much slower and cause file-watching problems.
5. Run everything (`claude`, `npm run ...`, `git`) from that Ubuntu terminal. VS Code can attach with the WSL extension.

### Option B — Native Windows
Possible if you prefer to stay in Windows.
1. Install Docker Desktop, Git for Windows, Node 24, `gh`, and Claude Code (native installer).
2. **Install Git for Windows.** With it, Claude Code uses Git Bash as its shell; without it, Claude Code falls back to PowerShell. The hook commands in `.claude/settings.json` use POSIX shell syntax, so use Git Bash. If Claude Code cannot find it, set `CLAUDE_CODE_GIT_BASH_PATH` (for example `C:\Program Files\Git\bin\bash.exe`) in your personal `.claude/settings.local.json` under `env`.
3. Run `npm run ...` from the same terminal you launch `claude` from. Line endings are forced to LF by `.gitattributes`, so Docker images and scripts keep working.
4. Keep the repo on a local NTFS drive (not a network share or synced folder such as OneDrive).

If PostgreSQL is already installed on your machine it probably uses port 5432. Set `POSTGRES_HOST_PORT=5434` in `.env` before `npm run up` (a second PostgreSQL install often takes 5433). If that port is also taken, pick any free one.

> Not yet verified on a real Windows machine. If a step fails, note it in `docs/lessons-learned.md` and fix the doc.

## One-time project setup
```bash
cp .env.example .env              # PowerShell: Copy-Item .env.example .env
npm run up                        # builds and starts postgres, backend and frontend; waits until healthy
npm run migrate                   # creates or updates the database tables
npm run lint && npm run test
npm run e2e:setup && npm run e2e
```
App: http://127.0.0.1:3000 · API docs: http://127.0.0.1:8000/api/docs · Test inbox: http://127.0.0.1:8025

### Stored files
Uploaded files are kept in the Docker volume `media`, by the `storage` service (SeaweedFS). `npm run down` keeps them; `docker compose down -v` deletes them together with the database.

### Sending real emails
By default every email lands in the test inbox and is not delivered. To send real ones, fill in the `SMTP_*` and `EMAIL_FROM` lines in `.env` (see `.env.example`), then run `npm run up` again. For Gmail, turn on 2-step verification and create an app password; your normal password will not work.

## Connect Claude Code to GitHub
1. Create a fine-grained token as described in [mcp-and-tools.md](mcp-and-tools.md).
2. Set it as a user environment variable named `GITHUB_MCP_PAT`:
   - Windows (native): `setx GITHUB_MCP_PAT "<token>"`, then open a **new** terminal. (Or use System Properties → Environment Variables.)
   - WSL / Linux / macOS: add `export GITHUB_MCP_PAT="<token>"` to `~/.bashrc` or `~/.zshrc`, then restart the shell.
3. Start `claude` in the repository root, approve the project MCP servers, and run `claude mcp list` to confirm.
4. Never paste the token into chat, `.env`, or any committed file.

## First-run checklist
- [ ] `npm run up` finishes with all three services healthy
- [ ] `npm run lint` and `npm run test` pass
- [ ] `claude mcp list` shows `github`, `playwright`, `context7` connected
- [ ] In Claude Code, `/help` lists the project skills (for example `/new-feature`) and `/agents` lists the project agents
- [ ] Try to make Claude edit `.env`: the hook must block it
- [ ] `gh auth status` is logged in
