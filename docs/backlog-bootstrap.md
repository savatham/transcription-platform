# Bootstrap backlog (Milestone 0)

Suggested first issues, in order. Product features come after these, derived from the [product brief](requirements/product-brief.md) with `/break-down-requirement`. Write each as a GitHub Issue with the feature template; a human moves its card to Ready.

## Human tasks (no AI needed)
1. Create the GitHub repository and push this scaffold.
2. Create the labels (commands in [git-workflow.md](git-workflow.md)).
3. Turn on branch protection, secret scanning with push protection, and Dependabot alerts.
4. Fill in `.github/CODEOWNERS`.
5. Complete [requirements/product-brief.md](requirements/product-brief.md).
6. Create the fine-grained GitHub token and set `GITHUB_MCP_PAT`.

## Platform slices
Slices 1 to 4 are done. From slice 5 on, [backlog/](backlog/README.md) replaces this table.

| # | Slice | Outcome | Needs ADR |
|---|---|---|---|
| 1 | Verify the scaffold in CI | CI is green on `main`; fix anything the first real run reveals (Docker build, actions, e2e) | |
| 2 | Bootstrap frontend | Next.js app (TypeScript strict, ESLint, Prettier, `typecheck` script), Dockerfile, compose service, CI wiring, one real page that shows API health | |
| 3 | Database foundation | SQLAlchemy and Alembic, first migration, integration-test harness with a real disposable database | |
| 4 | Typed API client | OpenAPI exported from the backend, client generated for the frontend, checked in CI for drift | |
| 5 | Core backend plumbing | Error shape and handler, request IDs, structured logging, settings validation | |
| 6 | Authentication | Sign-in and route protection | Yes (SSO vs built-in) |
| 7 | Storage and upload | Validated upload to object storage, `media_file` record | Yes (storage) |
| 8 | Job queue and worker | Jobs created and processed in the background, state machine implemented and tested | Yes (queue) |
| 9 | ASR interface and fake adapter | Full upload → "ready for review" flow working with the fake adapter, as a human journey | |
| 10 | Deepgram adapter | Real transcription behind the interface, mapping tests, opt-in live smoke test, cost metering | Yes (data handling) |

After slice 9 the product already works end to end with fake transcripts; slice 10 swaps in the real engine. Review, approval, and export slices follow from the brief.
