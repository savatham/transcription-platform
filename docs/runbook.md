# Runbook

> Stub. Complete this when the deployment target is decided (see open decision 5 in [architecture.md](architecture.md)). The `/release` skill depends on it.

## Environments
| Environment | URL | Deployed from | Data |
|---|---|---|---|
| Local | http://127.0.0.1:8000 | your machine | disposable |
| Staging | _tbd_ | _tbd_ | synthetic only |
| Production | _tbd_ | tagged release | real |

## Deploy
_Commands or pipeline steps to deploy a tagged image. Order: apply migrations (`alembic upgrade head`, run in the new backend image), then roll out the new version of the API and the worker._

## Roll back
_How to redeploy the previous image tag, and how to reverse the latest migration if needed. Migrations must stay backward compatible for one release so a code rollback is safe._

## Health and monitoring
- Liveness: `GET /api/v1/health` (the process is up; does not check the database)
- Readiness: `GET /api/v1/health/ready` (503 when the database is unavailable). Send traffic only when it returns 200; do not restart the container because of it.
- _Dashboards, alerts, and error tracking: tbd_

## Incidents
- Files stay on "Checking…": `SELECT kind, attempts, run_after FROM jobs;` shows waiting jobs. Rows with `run_after` in the past mean that no worker is running or that all are busy. Errors are in the worker's log, with the job ID.
- Stuck or failing transcription jobs: _how to list them, retry, or cancel_
- Vendor (Deepgram) outage or rate limiting: _what users see, how to pause submissions_
- Suspected data exposure: _who to contact, how to revoke tokens, how to rotate secrets_

## Routine operations
_Backups and restore test, retention and deletion jobs, secret rotation, dependency updates._
