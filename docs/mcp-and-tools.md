# MCP servers, plugins, and tools

Every extra tool costs context and widens what the AI can do. We install only what removes a real, recurring problem.

## Installed (project scope, `.mcp.json`)
| Server | Why we need it | Notes |
|---|---|---|
| **GitHub** (`https://api.githubcopilot.com/mcp/`, remote) | Read issues and PRs, create PRs, review: requirements live in GitHub | Toolsets limited to `context, issues, pull_requests, repos` via the `X-MCP-Toolsets` header. Token from the `GITHUB_MCP_PAT` environment variable. |
| **Playwright** (`@playwright/mcp`) | Lets the AI use the app in a real browser like a human tester, and reproduce UI bugs | Pinned to an exact version in `.mcp.json`; upgrade deliberately. |
| **Context7** (`@upstash/context7-mcp`) | Current, version-specific library docs; prevents the "wrong SDK version" mistakes, which are real here (Deepgram) | Works without a key; a free key raises rate limits. |

On first use Claude Code asks you to approve project MCP servers. Approve them deliberately. `claude mcp list` shows status.

## GitHub token (fine-grained personal access token)
Scope it to **this repository only**, with: Metadata (read), Contents (read), Issues (read/write), Pull requests (read/write). Add nothing else. Set an expiry. Store it as the environment variable `GITHUB_MCP_PAT` (see [environment-setup.md](environment-setup.md)). If your organisation prefers fewer moving parts, remove the GitHub MCP server and rely on the `gh` CLI, which this project also allows.

## Also used (not MCP)
- **`gh` CLI**: CI logs, labels, PR checks, and anything the MCP server does not cover. Log in once with `gh auth login`.
- **Docker / docker compose**: everything runs in containers for parity with CI.
- **Playwright test runner**: the permanent e2e suite.

## Deliberately not installed (add only when a real need appears)
- A database MCP server: the AI can run read-only queries through `docker compose` and tests; direct DB access from an AI is a risk with real data.
- Filesystem or shell MCP servers: Claude Code already has file and shell tools with a permission system.
- Docker MCP: `docker compose` commands are permitted directly.
- Error monitoring (Sentry) and project-management servers: add when you adopt those products.
- Many "just in case" servers. Each one adds tool descriptions to every request.

## Plugins
A plugin is a shareable bundle of the same pieces you have here (skills, agents, hooks, MCP config). **No plugins are required.** This repository's `.claude/` folder already is the project's toolkit. Two uses of plugins later:
1. Package this `.claude/` set as an internal plugin to reuse across your organisation's projects.
2. Add an official or vetted third-party plugin only if it replaces something you would otherwise write. Review its contents first: a plugin can run commands.

Deepgram also publishes agent skills for its SDK. They may help, but read them before installing; our `deepgram-asr` skill already encodes the project rules, and a third-party skill must not override them.

## Permissions tuning
Defaults are in `.claude/settings.json` (allow routine safe commands, ask for anything that publishes or modifies shared state, deny the dangerous). Personal changes go in `.claude/settings.local.json` (gitignored). Team-wide changes go through a PR to `.claude/settings.json`, reviewed by the code owners.
