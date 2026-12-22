# AI-assisted development workflow

## The loop (one small slice at a time)

```mermaid
flowchart LR
  A[Requirement<br/>GitHub Issue] --> B[Break down<br/>/break-down-requirement]
  B --> C{Human review<br/>label status:ready}
  C --> D[Plan<br/>planner agent]
  D --> E{Human approves plan}
  E --> F[Build<br/>contract → data → backend → frontend]
  F --> G[Test<br/>/human-test + lint + unit]
  G --> H[Independent review<br/>code-reviewer]
  H --> I[PR with evidence]
  I --> J{Human merges}
  J --> K[Next slice]
```

**Human gates (never skipped):** marking an issue `status:ready`, approving the plan, merging the PR, anything that deploys. Everything between the gates the AI does, with evidence.

## Why slices are small
A slice is one user-visible outcome, about a day, diff under ~400 lines. Small slices keep the AI's context focused, make review real, and make a wrong turn cheap to undo. Integration is continuous: each slice merges to `main` working end to end. There is no big "integrate all the pieces" phase at the end, because that is where large AI-built projects fail. The first slice is a thin walking skeleton through every layer; later slices add depth.

## Roles
| Who | Does |
|---|---|
| Human owner | Writes the product brief, approves ready/plan/merge, decides trade-offs |
| `planner` | Plans one slice |
| `backend-dev`, `frontend-dev`, `db-architect`, `devops-engineer` | Implement within their area |
| `qa-tester` | Acts as a human tester and writes the few e2e journeys worth keeping |
| `bug-hunter` | Reproduce → fix → prove |
| `code-reviewer` | Independent review. The author never reviews its own work |

## Session hygiene
- One issue per session. Start the next with a fresh session (`/clear`) so old context does not leak in.
- Plan Mode first for anything non-trivial; do not let Claude write code before the plan is approved.
- Keep `CLAUDE.md` files short and current. Move long procedures into skills and long reference into `docs/`. Stale rules are worse than none.
- Use git worktrees (`git worktree add ../tp-issue-42 -b feat/42-slug`) to run parallel sessions on separate issues without collisions.
- Never paste secrets or real audio into a session. Use `.env.example` names and synthetic fixtures.
- Prefer the cheaper model for mechanical work and the stronger one for planning and review. Watch usage; long sessions cost more.

## Trust, but verify
AI output is a draft by a fast junior engineer who has never run your system. Require evidence for every claim: real command output, real test runs, screenshots. "It should work" is not a result. Typical AI failure modes to look for are in `docs/code-review-checklist.md`.

## Feedback loop
When the AI makes a mistake that could recur, add one line to `docs/lessons-learned.md`. When the same lesson shows up twice, promote it into `CLAUDE.md`, a skill, a hook, or a CI check. Rules enforced by a hook or CI beat rules written in prose.
