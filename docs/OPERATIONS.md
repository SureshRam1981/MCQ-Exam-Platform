# Operations runbook
Copyright © 2026 Superimpose Technology Private Limited.

## Health & monitoring
- Liveness `GET /health/live` (no dependencies). Readiness `GET /health/ready` (also `/health`): 200 or 503 when the DB is unreachable. Point the load balancer at readiness.
- Logs: one JSON object per line on stdout (`ts, level, logger, msg, request_id`, plus `method, path, status, ms` for requests). Every response carries `X-Request-ID`; quote it when investigating.
- Alert on: readiness failing, HTTP 5xx rate, p95 latency, `jobs` rows `FAILED`, `PENDING` jobs older than 10 min, DB connections near the limit, free space on the shared volume.

```sql
SELECT status, count(*) FROM jobs GROUP BY status;
SELECT id, kind, tries, last_error FROM jobs WHERE status='FAILED' ORDER BY updated_at DESC;
SELECT count(*) FROM attempts WHERE status='IN_PROGRESS' AND deadline_at < now();  -- should stay ~0
```

## Backup & restore
- PostgreSQL: nightly `pg_dump -Fc gmep` plus WAL archiving/PITR if loss of a few minutes is unacceptable. Test restores quarterly.
- Shared volume (`uploads`): snapshot it with the database; the DB references files by relative key.
- Restore: restore DB and volume from the same point, run `alembic upgrade head`, start services.

## Runbook
| Symptom | Likely cause | Action |
|---|---|---|
| Uploads stay "Processing" | no worker, or all busy | `docker compose ps worker`; scale workers; check `jobs` |
| Import shows FAILED | parser error after 3 tries | read `jobs.last_error`; fix, then **Re-parse** in the admin portal |
| Job stuck RUNNING | worker died | auto-recovers after the lease (default 15 min) |
| Everyone signed out | `GMEP_SECRET_KEY` differs between instances or changed | set identical key everywhere |
| 403 `CSRF_REJECTED` from a script | missing header | send `X-Requested-With: gmep` on POST/PUT/PATCH/DELETE |
| User locked out | 5 failed sign-ins | wait 15 min or admin resets password in Users |
| Readiness 503 | DB down / pool exhausted | check Postgres, `GMEP_DB_POOL_SIZE`, PgBouncer |
| Images missing | volume not mounted on an instance | mount the same volume on every web/worker |

## Routine
Rotate `GMEP_SECRET_KEY` (signs everyone out) after a suspected leak. Purge completed jobs periodically: `DELETE FROM jobs WHERE status='DONE' AND updated_at < now() - interval '30 days';`. Review admin accounts monthly.
