---
name: write-migration
description: "Create a safe, reversible Alembic migration and update the data-model docs. Use for any database schema change."
---

# Write a migration

1. **Design first.** State the change, the queries that need it, and the indexes. Update the ER diagram and conventions in `docs/database-design.md`.
2. **Generate.** From `backend/`, create the revision with Alembic autogenerate, then **read and edit it by hand**. Autogenerate misses renames, constraints, and data moves.
3. **Rules.**
   - One logical change per migration; descriptive message; sequential history.
   - Always implement `downgrade()`, and make it work.
   - Safe on a populated table: add column nullable → backfill → add `NOT NULL`. Create indexes in a way that does not lock large tables (for PostgreSQL, `CONCURRENTLY` in a non-transactional block).
   - Never drop or rename in the same release as the code stops using it (expand, then contract in a later release).
   - Foreign keys with explicit `ON DELETE`; check constraints for status columns.
   - No application imports in migrations; use SQL or lightweight table definitions so old migrations never break when models change.
4. **Prove it.** Against a throwaway database: upgrade from empty to head, downgrade one step, upgrade again; then do the same with seeded data. Save the command output.
5. **Never edit** a migration that exists on `origin/main` (a hook enforces this). Fix forward with a new migration.
6. **Commit** the migration, model changes, and docs together; list the data-loss or locking risk in the PR (even if "none").
