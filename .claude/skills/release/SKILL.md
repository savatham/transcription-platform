---
name: release
description: "Prepare and verify a release: confirm CI, review migrations, write the changelog, tag, build images, smoke-test, and document rollback. Use only when the human asks to cut a release."
disable-model-invocation: true
argument-hint: "[version, e.g. 0.2.0]"
---

# Release $ARGUMENTS

Deployment target is not decided yet. Complete steps 1–6 now; add the deploy and rollback commands to `docs/runbook.md` once the target exists.

1. **Preconditions.** On `main`, up to date, working tree clean. `gh run list --branch main --limit 1` shows green CI. Stop if not.
2. **Scope.** List merged PRs since the last tag (`git log <last-tag>..HEAD --oneline`). Confirm every one links an issue.
3. **Migrations.** List new migrations since the last tag. Confirm each has been run up and down in CI or locally, and note any that lock tables or drop data. Decide the deploy order (migrate first, then code) and write the rollback for each.
4. **Changelog.** Update `CHANGELOG.md` from conventional commits: Added, Changed, Fixed, Security.
5. **Verify.** Run the full suite in Docker: `npm run lint`, `npm run test`, `npm run e2e`. Build the production images and start the stack from them; run a smoke test through the browser: upload, transcribe (fake adapter), review, export.
6. **Tag.** Show the human the changelog and the exact commands for tagging `v$ARGUMENTS` and pushing the images. **Wait for explicit approval** before `git tag`, `git push`, or any deploy command.
7. **After deploy** (human-run until automated): smoke test production, watch error rate and job failures for 30 minutes, and be ready to roll back using the documented steps.
