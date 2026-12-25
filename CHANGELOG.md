# Changelog

All notable changes are recorded here, following [Keep a Changelog](https://keepachangelog.com/) and semantic versioning. Generated from conventional commits by the `/release` skill.

## [Unreleased]

### Added
- Upload one audio or video file of up to 2 GB, with progress, and see it in "Your files". The size limit and file types are settings.
- Local file storage (SeaweedFS), which works like Amazon S3.
- Sign up, sign in and sign out with email and password. A code sent by email proves the address before the account is created, and replaces a forgotten password.
- Local test inbox (Mailpit) at http://127.0.0.1:8025.
- One error shape for every API error, a request ID on every response, JSON logs, and settings checked at startup.
- Typed API client generated from the committed contract (`contract/openapi.json`), with checks that fail when either is out of date.
- Database foundation: SQLAlchemy, Alembic migrations, and a readiness check at `/api/v1/health/ready`.
- Next.js frontend with a page that shows whether the API is reachable.
- Project scaffold: Claude Code configuration, CI, documentation, minimal FastAPI backend.
