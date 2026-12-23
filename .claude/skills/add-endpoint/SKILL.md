---
name: add-endpoint
description: "Add or change a FastAPI endpoint following the project layering, contract-first, error shape, and test rules. Use when a task adds or modifies an API route."
---

# Add an API endpoint

1. **Contract first.** Define the request and response Pydantic schemas in `app/modules/<feature>/schemas.py`. Choose the path under `/api/v1`, the HTTP method, status codes, and every error case. Commit the schema change before the logic.
2. **Layers.**
   - `router.py` — parse input, call the service, return the schema. No business rules, no SQL.
   - `service.py` — business rules and orchestration. No HTTP types.
   - `repository.py` — all database access. Return domain objects, not raw rows.
   - Vendors (Deepgram, storage) only through interfaces in `app/integrations/`.
3. **Errors.** Raise domain exceptions; the shared handler maps them to the single error shape documented in `docs/coding-standards.md`. Never return ad-hoc error dicts.
4. **Validation and auth.** Validate at the edge with the schema. Apply the auth dependency to every route that is not explicitly public. Check object-level ownership in the service, not just that the user is logged in.
5. **Long work.** Anything that can take more than a second (transcription, export) enqueues a job and returns a job ID. It never blocks the request.
6. **Docs.** Give the route a summary, tags, and `responses=` for each error. Check the generated OpenAPI is correct.
7. **Tests.** One API-level integration test for the happy path and one for each meaningful failure (invalid input, not found, forbidden). Add unit tests only for non-trivial service logic.
8. **Frontend handoff.** Run `npm run api:generate` from the repo root and commit `contract/openapi.json` and `frontend/src/lib/api/schema.d.ts` together. The backend test and the frontend lint fail if either is out of date. Note the change in the PR.
