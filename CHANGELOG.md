# Changelog

All notable changes are recorded here, following [Keep a Changelog](https://keepachangelog.com/) and semantic versioning. Generated from conventional commits by the `/release` skill.

## [Unreleased]

### Added
- One error shape for every API error, a request ID on every response, JSON logs, and settings checked at startup.
- Typed API client generated from the committed contract (`contract/openapi.json`), with checks that fail when either is out of date.
- Database foundation: SQLAlchemy, Alembic migrations, and a readiness check at `/api/v1/health/ready`.
- Next.js frontend with a page that shows whether the API is reachable.
- Project scaffold: Claude Code configuration, CI, documentation, minimal FastAPI backend.
