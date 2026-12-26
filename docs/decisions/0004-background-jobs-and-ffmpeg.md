# ADR 0004: Background jobs and FFmpeg

- **Status:** Accepted
- **Date:** 2026-12-25
- **Deciders:** Product owner

## Context
Checking a recording takes seconds to minutes, which is too long for a web request. It needs a program that reads every audio and video format. Transcription will need the same kind of background work.

## Options considered
1. **A queue inside PostgreSQL**: nothing extra to run or pay for, and a job is saved together with the data it is about. Suits up to some tens of jobs a second.
2. **Redis with Arq or Celery**: faster at high volume, but one more service to run, and jobs and data can disagree after a crash.

## Decision
Option 1: a `jobs` table and a worker process (`app/workers/main.py`), which runs the same code as the API in its own image.
- A worker claims a job with a PostgreSQL advisory lock on its connection. If the worker dies, the claim ends and another worker takes over.
- A job can run more than once, so every handler must be safe to repeat.
- A failing job is tried 5 times in about 14 minutes, then the user is told.

**FFmpeg** reads the files. We use Debian's own package (7.1 today, licence GPL), which gets Debian's security updates. It runs as a separate program on our servers and we do not hand it out, so its licence does not affect our code. It is only in the worker and test images.
- It is told the format and may only read local files, so a crafted file cannot make it open others. The worker has a memory limit and runs without administrator rights.
- The prepared copy is AAC, one channel, 64 kbit/s: about 30 MB an hour, playable in every browser.

## Consequences
- Every deployment must run at least one worker, with memory limits and enough disk for one original (2 GB) for each worker, and must restart it when it exits.
- One worker checks one file at a time. Start more workers to do more at once.
- Database poolers that share connections between clients (transaction mode) would break the claims. Workers must connect directly.
- Silence gaps of over a minute inside a file are shortened in the copy.
- Rebuild the worker image regularly to get security updates.
