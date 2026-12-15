# Changelog
Copyright © 2026 Superimpose Technology Private Limited.

## 0.3.0 – Multiple exams with numbers and access control
- Every exam has a unique **exam number** (e.g. `AZ-104`, stored upper-case) and a name; the number is required when an exam is first published and is kept across revisions.
- **Per-candidate access**: an exam is either `ASSIGNED` (only chosen candidates; the default for new exams) or `ALL`. Candidates see and start only exams they may take; administrators may take any exam. Revoking access hides the exam and blocks new/resumed attempts but keeps past results visible.
- Admin portal: new **Exams & Access** page (edit name/number, assign candidates with search and bulk select); publish form has an exam-number field. Exam portal: exam number badges and search.
- Migration `0004_exam_access`. Existing exams become `ALL` so no one loses access; give them a number via *Edit details*. Migrations 0003/0004 no longer rebuild tables on SQLite (fixes failures on databases that already contain data); covered by a regression test.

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
