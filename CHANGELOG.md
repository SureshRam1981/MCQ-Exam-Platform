# Changelog
Copyright © 2026 Superimpose Technology Private Limited.

## 0.2.0 – Production readiness
- **Multi-instance**: PostgreSQL support, Alembic-only schema, bounded connection pools, no in-process state.
- **Two portals**: `/admin/` (upload, review, publish, users) and `/exam/` (take tests).
- **Authentication**: email + password (scrypt), signed stateless sessions, roles ADMIN/CANDIDATE, lockout, CSRF header, password change, user management. Attempts are now private to their owner.
- **Background jobs**: PDF parsing/OCR moved to a database-backed queue with leases and retries (`python -m app.worker`); uploads return immediately.
- **Concurrency**: DB-enforced single active attempt per user and exam; row locks on save/submit; expiry sweeper closes abandoned attempts.
- **Shared storage** abstraction with atomic writes and path-traversal protection.
- **Operations**: JSON logs with request ids, `/health/live` and `/health/ready`, security headers, production config validation, Dockerfile, docker-compose, nginx.
- Fix: `matrix_cells.choice_key` widened to 255 chars (found by running the suite on PostgreSQL).
- Migration `0003_production`. Existing single local user is adopted as the first administrator via `GMEP_BOOTSTRAP_ADMIN_*`.

## 0.1.0
Single-user local application: PDF import, review, publish, timed attempts, scoring.
