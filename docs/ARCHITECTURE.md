# Architecture
Copyright © 2026 Superimpose Technology Private Limited.

```
 browsers ──► load balancer (nginx / cloud LB, TLS)
                 ├──► web #1 ┐
                 ├──► web #2 ├──► PostgreSQL  (all state, job queue, sessions' user records)
                 └──► web #N ┘        ▲
                                      │ claims jobs / sweeps attempts
                      worker #1..M ───┘
 web + worker ──► shared volume (uploaded PDFs, extracted question images)
```

## Principle: instances are interchangeable
No request depends on memory of a previous request or on which instance served it.

| Concern | Single-instance original | Now |
|---|---|---|
| Database | SQLite file | PostgreSQL; schema only through Alembic (`alembic upgrade head`, run once per release) |
| Sessions | none | HMAC-signed cookie containing user id, version and expiry; verified with the shared `GMEP_SECRET_KEY`. Bumping `session_version` revokes all sessions of a user |
| Slow work | parsing/OCR inside the upload request | `jobs` table; workers claim with a conditional UPDATE + lease; retries with back-off; crashed worker's job is re-claimed when the lease expires |
| One active attempt | checked in code | partial unique index `uq_attempts_one_active`; the losing racer resumes the winner's attempt |
| Save vs. submit races | none | attempt row locked (`SELECT … FOR UPDATE`) in save/submit/read; `results.attempt_id` unique makes scoring idempotent |
| Abandoned attempts | closed on next access only | worker sweeper closes expired attempts (`SKIP LOCKED`, idempotent) |
| Files | local disk | shared volume; atomic temp-file + rename; keys relative to `GMEP_UPLOAD_DIR` |
| Duplicate upload race | check then insert | unique `sha256`; `IntegrityError` mapped to `DUPLICATE_UPLOAD` |
| OCR engine | per web process | only workers load it |

## Modules
- `app/api/` – routers: `auth`, `users` (admin), `imports`/`drafts` (admin), `attempts` (any signed-in user), `assets`, `health`.
- `app/services/` – `importer`, `parser`, `pdf_extract`, `hotspot` (OCR), `drafts`, `attempts`, `auth`, `jobs`, `storage`.
- `app/worker.py` – job loop + expiry sweeper. `app/cli.py` – create users from the shell.
- `app/static/{shared,admin,exam}` – the two portals and their common code.

## Exams and access
`exams` carry `exam_number` (unique) and `access_mode`; `exam_access(exam_id, user_profile_id)` lists assigned candidates. `services/exams.can_take` is checked when listing the catalogue and when starting/resuming an attempt; ownership of attempts (not access) governs viewing past results.

## Roles
`ADMIN` may use every endpoint. `CANDIDATE` may use only `/auth/*`, `/exams`, `/attempts*`, and images of non-draft exams. The answer key is never sent during an attempt; it appears only in the post-submission result.

## Data lifecycle
upload → `source_documents` (RECEIVED) + job → worker parses (PROCESSING → PARSED/FAILED) → draft revision → admin edits → publish (immutable revision) → candidates attempt → scored result.

## Known limits
- The shared volume must be a network filesystem (NFS/EFS/Azure Files) when instances run on different hosts. Swapping `storage.py` for object storage (S3/Blob) is a contained change.
- Login lockout is per account; add IP rate limiting at the load balancer for volumetric protection.
- Timer authority is the server clock (UTC); keep hosts NTP-synchronised.
