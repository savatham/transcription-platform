# ADR 0003: File storage

- **Status:** Accepted
- **Date:** 2026-12-24
- **Deciders:** Product owner

## Context
Users upload private files of up to 2 GB. They must not pass through the API's memory, and the choice of cloud is still open.

## Options considered
1. **S3-compatible storage**: offered by every large cloud, and browsers can upload straight to it.
2. **A folder on the server**: simplest, but ties us to one server, and every upload passes through the API.
3. **The database**: not suitable for files of this size.

For local use, MinIO was the plan, but its free version is no longer maintained (2026). SeaweedFS 4.59 is maintained, has an open licence (Apache 2.0) and passed our trial: signed links, size limits, browser rules and a 2 GB file.

## Decision
Option 1, with SeaweedFS locally and `boto3` (Apache 2.0) in `app/integrations/storage.py`, the only place that knows about S3.
- The API returns a signed link. It allows one upload, of exactly the announced size and type, started within 15 minutes.
- The browser sends the file, then asks the API to finish. The API checks the size and the first bytes, and deletes files that are not what their name says.
- A link stops working once its file has arrived, so a checked file cannot be swapped.
- Storage keys contain only IDs, never file names.
- Playing and downloading use signed links too, valid for 10 minutes ([ADR 0010](0010-sharing-files.md)). The player gets a new one when it needs more of a long recording. Anyone who has such a link can use it until then.
- A deleted file is hidden at once, and the worker deletes what is stored. The upload link would work again after that, and a check may still be running, so the worker deletes once more about 12 hours later. Only then does the row go.

## Consequences
- The storage must be reachable from browsers, and must allow uploads from our own address only (CORS).
- One upload is one request, so a lost connection means starting again. Uploading in parts comes with #24. A single request can hold at most 5 GB.
- An abandoned or refused upload leaves a row, and possibly a file, that nobody sees. The row stays so the clean-up in #24 can find the file.
- The first bytes show the type, not that the file plays. The full check comes with #25.
- Nothing yet limits how much one user can store. This needs a decision before launch.
- Deleting a user deletes the rows, not the files. Files must be deleted first once accounts can be deleted.
- Before deploying: add a rule to the bucket that removes unfinished uploads in parts, as a safety net.
- Before deploying: create the bucket, keep it private, and turn on encryption and backups. On Amazon S3 the app needs `s3:PutObject`, `s3:GetObject`, `s3:DeleteObject`, and `s3:ListBucket` (without it, a missing file looks like an outage).
