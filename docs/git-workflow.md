# Git and GitHub workflow

## Setup phase: direct pushes to `main` (temporary)
Agreed 2026-12-23. Until the first feature slice starts, setup work is committed straight to `main` without a PR. This section overrides the PR, branch and branch protection rules here and in the other docs. Everything else still applies, including human approval of the plan.

Before every push:
1. `npm run lint`, `npm run test` and `npm run e2e` pass locally in Docker (for a docs-only change, read the diff instead).
2. The `code-reviewer` agent has reviewed any code change and Blockers are fixed.
3. `git diff --name-status origin/main -- backend/migrations/versions` lists only added files (`A`). CI runs this check on PRs only.

After every push, check the CI run on `main`. If it is red, fixing it comes before any other work. Evidence that would go in a PR goes in the commit body.

**This ends when the first feature slice starts:** delete this section and its mentions in `CLAUDE.md` and `definition-of-done.md`, then turn on the branch protection below.

## Branching
Trunk-based: `main` is always releasable. Work happens on short-lived branches from `main`, merged by PR (squash or rebase merge, never long-lived).
Names: `feat/<issue>-<slug>`, `fix/<issue>-<slug>`, `chore/<slug>`, `docs/<slug>`.

## Commits
Conventional commits: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`, `ci:`. Imperative, under ~72 characters, with a body explaining why when it is not obvious. One logical change per commit; contract and migration changes are their own commits.

## Pull requests
One slice per PR, linked to its issue, filled from the template with real evidence. Target under ~400 changed lines. Draft PRs are fine for early review.

## Requirements live in GitHub Issues
Work is tracked on the [project board](https://github.com/users/savatham/projects/3) (private). Cards in a column are in build order, top first.

| Column | Meaning | Who moves a card here |
|---|---|---|
| Backlog | Written, not yet approved. **AI does not start these.** | Anyone; new issues start here |
| Ready | Reviewed; criteria are clear; AI may plan it | **Only the owner** |
| In Progress | Plan approved, being built | AI |
| Code Review | Built, under independent review | AI |
| Ready for QA | Review passed | AI |
| QA in Progress | Being tested against the acceptance criteria | AI |
| Rework | Review or testing found a problem | AI or owner |
| Done | Merged; the issue closes and the card moves by itself | Owner, by merging |

An Epic stays in Backlog until its first issue starts, then In Progress until its last issue is Done.

The Ready column is a security control as much as a process step: it stops untrusted issue text from steering the AI (see [security.md](security.md)). If a card is in Ready and the owner has not mentioned it, the AI asks before planning.

**Work type** (a field on the board): Epic, Feature, User Story, Task, Bug or Enhancement. Labels `size:s` and `size:m` give the slice size; anything bigger should be split.

## Branch protection for `main` (repository settings)
- Require a pull request before merging; require at least 1 approval (a human); dismiss stale approvals on new commits.
- Require status checks: `Backend lint, types, tests`, `Frontend lint, types, tests, build`, `End-to-end (human-style journeys)`, `Secret scan`, `Merged migrations unchanged`.
- Require branches to be up to date; require conversation resolution.
- Require review from Code Owners once `.github/CODEOWNERS` is filled in.
- Block force pushes and deletions. Restrict who can push to `main` (nobody directly).
- Enable secret scanning with push protection, Dependabot alerts, and code scanning if available on your plan.

## Parallel AI sessions
Use worktrees so sessions do not collide: `git worktree add ../tp-42 -b feat/42-slug`. One issue per worktree, one Claude session per worktree.
