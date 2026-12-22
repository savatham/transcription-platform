# Git and GitHub workflow

## Branching
Trunk-based: `main` is always releasable. Work happens on short-lived branches from `main`, merged by PR (squash or rebase merge, never long-lived).
Names: `feat/<issue>-<slug>`, `fix/<issue>-<slug>`, `chore/<slug>`, `docs/<slug>`.

## Commits
Conventional commits: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`, `ci:`. Imperative, under ~72 characters, with a body explaining why when it is not obvious. One logical change per commit; contract and migration changes are their own commits.

## Pull requests
One slice per PR, linked to its issue, filled from the template with real evidence. Target under ~400 changed lines. Draft PRs are fine for early review.

## Requirements live in GitHub Issues
| Label | Meaning |
|---|---|
| `type:feature` · `type:bug` · `type:chore` | Kind of work |
| `status:draft` | Written, not yet reviewed. **AI does not start these.** |
| `status:ready` | A human reviewed it; criteria are clear; AI may implement |
| `status:blocked` | Waiting on a decision or another issue |
| `size:s` · `size:m` | Slice size. Anything bigger should be split. |

Lifecycle: `draft` → (human review) → `ready` → PR opened → merged → issue closed by `Closes #n`. Only maintainers can apply `status:ready`. This is a security control as much as a process step: it stops untrusted issue text from steering the AI (see [security.md](security.md)).

Create the labels once (works in PowerShell, Bash, and WSL):
```
gh label create "type:feature" --color 1d76db
gh label create "type:bug" --color d73a4a
gh label create "type:chore" --color cfd3d7
gh label create "status:draft" --color fbca04
gh label create "status:ready" --color 0e8a16
gh label create "status:blocked" --color b60205
gh label create "size:s" --color c5def5
gh label create "size:m" --color c5def5
```

## Branch protection for `main` (repository settings)
- Require a pull request before merging; require at least 1 approval (a human); dismiss stale approvals on new commits.
- Require status checks: `Backend lint, types, tests`, `Frontend lint, types, tests, build`, `End-to-end (human-style journeys)`, `Secret scan`, `Merged migrations unchanged`.
- Require branches to be up to date; require conversation resolution.
- Require review from Code Owners once `.github/CODEOWNERS` is filled in.
- Block force pushes and deletions. Restrict who can push to `main` (nobody directly).
- Enable secret scanning with push protection, Dependabot alerts, and code scanning if available on your plan.

## Parallel AI sessions
Use worktrees so sessions do not collide: `git worktree add ../tp-42 -b feat/42-slug`. One issue per worktree, one Claude session per worktree.
