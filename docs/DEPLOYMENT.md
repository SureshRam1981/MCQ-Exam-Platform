# Deployment
Copyright © 2026 Superimpose Technology Private Limited.

## Requirements
Docker 24+ (or Python 3.14 + PostgreSQL 15+), HTTPS in front of the app (cookies are `Secure`), a volume shared by all web and worker containers.

## 1. Configure
```bash
cp .env.production.example .env.production
python -c "import secrets; print(secrets.token_urlsafe(48))"   # -> GMEP_SECRET_KEY
```
The app **refuses to start** in production if: the secret is default/short, the DB is SQLite, `GMEP_INLINE_JOBS=true`, or `GMEP_COOKIE_SECURE` is false.

| Variable | Default | Meaning |
|---|---|---|
| `GMEP_DATABASE_URL` | sqlite | `postgresql+psycopg://user:pw@host:5432/gmep` |
| `GMEP_SECRET_KEY` | – | ≥32 chars, **identical on all instances** |
| `GMEP_ENVIRONMENT` | development | `production` enables the safety checks and disables `/docs` |
| `GMEP_COOKIE_SECURE` | false | must be true in production |
| `GMEP_ALLOWED_HOSTS` | `*` | comma list of public host names |
| `GMEP_UPLOAD_DIR` | `./data/uploads` | shared volume path |
| `GMEP_MAX_UPLOAD_SIZE_MB` / `GMEP_MAX_PDF_PAGES` | 50 / 300 | upload limits (keep nginx `client_max_body_size` above) |
| `GMEP_DB_POOL_SIZE` / `GMEP_DB_MAX_OVERFLOW` | 10 / 10 | per process; total ≤ Postgres `max_connections` |
| `GMEP_SESSION_TTL_MINUTES` | 480 | sign-in lifetime |
| `GMEP_ALLOW_SELF_REGISTRATION` | false | let candidates create accounts |
| `GMEP_MAX_FAILED_LOGINS` / `GMEP_LOCKOUT_MINUTES` | 5 / 15 | lockout |
| `GMEP_BOOTSTRAP_ADMIN_EMAIL` / `_PASSWORD` | – | first admin, created at start if no admin exists |
| `GMEP_JOB_POLL_SECONDS`, `GMEP_JOB_LEASE_SECONDS`, `GMEP_JOB_MAX_TRIES`, `GMEP_SWEEP_INTERVAL_SECONDS` | 2, 900, 3, 60 | worker tuning (lease must exceed the longest parse) |
| `GMEP_LOG_LEVEL`, `GMEP_LOG_JSON` | INFO, false (true in production) | logging |

## 2. Run
```bash
docker compose --env-file .env.production up -d --build --scale web=3 --scale worker=2
```
Order is enforced: `db` healthy → `migrate` (alembic) completes → `web`/`worker` start → `lb`.
Public entry: port 8080 of the `lb` service; put TLS in front (cloud LB, or add certificates to nginx).

## 3. Without Docker
```bash
pip install ".[ocr]"
alembic upgrade head                      # once per release, not per instance
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4 --proxy-headers   # on each web host
python -m app.worker                      # on each worker host (as a systemd service)
```
Create more users: `python -m app.cli create-user EMAIL` / `create-admin EMAIL`.

## 4. Upgrade (zero downtime)
1. Build the new image. 2. Run `alembic upgrade head` (migrations are additive; run as the one-shot `migrate` service). 3. Roll web instances one at a time, then workers. Roll back by redeploying the previous image; downgrade migrations only if no new data depends on them.

## 5. Existing single-user data
Set `GMEP_BOOTSTRAP_ADMIN_*` before first start: the old local user (and its attempt history) becomes that administrator. Move `data/uploads/` content to the shared volume; copy SQLite data to PostgreSQL with `pgloader` or re-import PDFs.

## 6. Capacity guidance
Web instances are stateless – scale on CPU/latency. Workers scale with upload volume (parsing is CPU heavy, OCR more so). Keep `instances × workers_per_instance × (pool_size+overflow)` below Postgres `max_connections` or add PgBouncer.
